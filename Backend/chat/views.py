"""
HTTP surface for standalone chat.

These views do transport only: authenticate, parse, delegate, serialise. The
conversation logic lives in `pipeline` / `agent`, so the streaming and
non-streaming endpoints cannot drift apart — they are the same call with a
different `EventSink`. The plumbing they sit on is split out too:
`streaming_http` owns request and response mechanics, `attachments` owns the
file and RAG lifecycle.
"""
from __future__ import annotations

import asyncio
import json
import logging
from uuid import UUID

from adrf.decorators import api_view
from asgiref.sync import async_to_sync, sync_to_async
from drf_spectacular.utils import extend_schema, inline_serializer
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import APIException
from rest_framework.decorators import (
    action,
    api_view as sync_api_view,
    parser_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from workflow_backend.thresholds import (
    DOCUMENT_EXTRACT_CAP,
    IS_LARGE_FILE_THRESHOLD,
    LARGE_FILE_PREVIEW_LENGTH,
    MAX_ATTACHMENTS_PER_SESSION,
)

from core.http.throttling import UploadThrottle

from chat.sources import attachments
from chat.turn import runs
from .turn.events import Event
from .models import ChatAttachment, ChatMessage, ChatSession
from .turn.pipeline import (
    TurnError,
    TurnRequest,
    paused_thread_id,
    persist_interrupted_answer,
    run_chat_turn,
)
from .turn import versions
from .turn.agent import ApprovalRefused, approve_tool_call
from .serializers import (
    ChatAttachmentSerializer,
    ChatSessionListSerializer,
    ChatSessionSerializer,
)
from .transport.streaming_http import (
    authenticate,
    empty_stream,
    get_session,
    json_body,
    serialize_message,
    stream_response,
    unauthenticated,
)

logger = logging.getLogger(__name__)


# ── Sessions ─────────────────────────────────────────────────────────────────

class NotInOrganisation(APIException):
    """A chat asked to start in an org the caller is not in.

    Unknown and foreign ids produce this same answer, so the response cannot
    be used to find out which org ids exist.
    """
    status_code = 400
    default_detail = 'You are not in that organisation.'
    default_code = 'not_in_organisation'


def _requested_org_id(value):
    """An org id from the request, or None when it is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _org_fields(user, data) -> dict:
    """The org a new chat belongs to, and its starting share setting.

    Three cases. An `org` key naming an org the user is in starts the chat in
    that org; `null` makes a personal chat; no `org` key takes the owner's
    *active* org, as before. Membership is read live (`core.orgs.is_member`),
    and an org the user is not in is refused rather than quietly replaced by
    the active one. The chat's org is fixed here at creation and never again,
    so its solutions have one home (`solutions/`). An explicit
    `share_solutions` wins over the org's default. A failed read of the
    active org means a personal chat — never an org the user may not be in.
    """
    from core import orgs
    from core.models import Organization

    share = data.get('share_solutions')
    if 'org' in data:
        raw = data.get('org')
        if raw is None:
            return {'org': None, 'share_solutions': False}
        org_id = _requested_org_id(raw)
        if org_id is None or not orgs.is_member(user.id, org_id):
            raise NotInOrganisation()
        org = Organization.objects.get(id=org_id)
    else:
        try:
            org_id = orgs.active_org_id(user)
            if not org_id:
                return {'org': None, 'share_solutions': False}
            org = Organization.objects.get(id=org_id)
        except Exception:  # noqa: BLE001
            return {'org': None, 'share_solutions': False}
    return {'org': org,
            'share_solutions': org.share_by_default if share is None else bool(share)}


class ChatSessionViewSet(viewsets.ModelViewSet):
    """CRUD for standalone chat sessions."""

    serializer_class = ChatSessionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        sessions = ChatSession.objects.filter(user=self.request.user).select_related('org')
        if self.action == 'list':
            return sessions
        # The transcript and each message's attachments, in two queries rather
        # than one per message.
        return sessions.prefetch_related('messages__attachments')

    def get_serializer_class(self):
        if self.action == 'list':
            return ChatSessionListSerializer
        return ChatSessionSerializer

    def perform_create(self, serializer) -> None:
        # A new conversation starts at the account's default autonomy, not
        # always at ask: someone who chose Auto should not have to choose it
        # again every morning. An explicit value on the request wins — read
        # from the raw input, because the serializer already filled the model
        # default by validation time and the two are indistinguishable there.
        extra = _org_fields(self.request.user, self.request.data or {})
        if not (self.request.data or {}).get('autonomy'):
            try:
                from core.models import UserProfile

                profile = UserProfile.objects.filter(user=self.request.user).first()
                autonomy = (getattr(profile, 'default_autonomy', '') or 'ask')
            except Exception:  # noqa: BLE001 — a profile read must not stop a chat
                autonomy = 'ask'
            if autonomy not in ('ask', 'auto', 'plan'):
                autonomy = 'ask'
            serializer.save(user=self.request.user, autonomy=autonomy, **extra)
        else:
            serializer.save(user=self.request.user, **extra)

    @extend_schema(
        responses={200: inline_serializer('ChatLiveRuns', {'live_runs': serializers.IntegerField()})},
    )
    @action(detail=True, methods=['get'], url_path='live')
    def live(self, request, pk=None):
        """How many things are running in this chat: the live turn and every run it started.

        The delete confirm reads this to warn the person first, because deleting
        the chat stops all of them (`perform_destroy`).
        """
        session = self.get_object()
        return Response({'live_runs': live_run_count(session, request.user)})

    def perform_destroy(self, instance) -> None:
        """Stop what is running in the chat, then delete it with its RAG documents
        and vector index. Deleting is the same as Stop plus removal (C10)."""
        async_to_sync(stop_chat_work)(instance, self.request.user)
        attachments.purge_session(instance)
        instance.delete()


# ── Sending messages ─────────────────────────────────────────────────────────

PATH_CHANGED_ERROR = (
    "This conversation changed in another tab. Reload to continue; "
    "your text is still here.")


async def _branch_refusal(session, payload):
    """Refuse a branch send before anything runs: (status, body), or None.

    A malformed branch, or one sent with an approval, is 400. A
    `path_version` the chat has moved past is 409 `path_changed` (plan D9),
    so the client reloads instead of cutting a message it has not seen. The
    engine checks the version again inside its transaction, for the race.
    """
    if not isinstance(payload, dict) or payload.get("branch") is None:
        return None
    try:
        turn = TurnRequest.parse(payload)
    except TurnError as exc:
        return 400, {"error": str(exc)}
    current = await sync_to_async(versions.current_path_version)(session)
    if turn.branch["path_version"] != current:
        return 409, {"code": "path_changed", "error": PATH_CHANGED_ERROR}
    return None


def _turn_error_response(exc: TurnError) -> Response:
    """A refused send: 409 for a stale path (D9), otherwise 400."""
    if exc.code == "path_changed":
        return Response({"code": exc.code, "error": str(exc) or PATH_CHANGED_ERROR},
                        status=status.HTTP_409_CONFLICT)
    return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def _checked_approval_requested(payload) -> bool:
    """Whether the body asks for an approval that must be checked up front."""
    return isinstance(payload, dict) and bool(
        payload.get("match") or payload.get("edited_arguments") is not None)


async def _apply_narrowed_approval(session, user, payload) -> str | None:
    """Record a narrowed or edited approval before the turn starts; return the refusal.

    `run_chat_turn` approves through `approve_tool_call` but has no notion of
    `match` or of an edit (B3), so such an approval is written here first, by
    the same function. The turn's own approve then finds the call already
    approved, the session rule and the edit already in place: both writes are
    idempotent. Refused here, the turn never starts and the card stays paused.

    Memory-off sessions get a throwaway checkpoint id per request (see
    `pipeline._thread_id`); the paused turn's own thread is resolved via
    `pipeline.paused_thread_id` (C1), so a narrowed/edited approval finds
    the call it is narrowing. A refusal now means genuinely no paused call.
    """
    if not _checked_approval_requested(payload):
        return None
    match = payload.get("match")
    edited = payload.get("edited_arguments")
    approval = (payload.get("approve_tool_call") or "").strip()
    if not approval:
        return None
    try:
        await approve_tool_call(
            await paused_thread_id(session), approval,
            remember=bool(payload.get("remember_approval")),
            scope=str(payload.get("approval_scope") or "").strip().lower(),
            session_key=str(session.id),
            user_id=user.id,
            match=match or None,
            arguments=edited,
        )
    except ApprovalRefused as exc:
        return str(exc)
    return None


@api_view(["POST"])
@permission_classes([IsAuthenticated])
async def send_message(request, session_id: str):
    """
    Send a message and wait for the complete reply.

    Same pipeline as the streaming endpoint with events discarded. Prefer
    `send_message_stream` in the UI — this one holds the connection open for the
    whole turn, tool calls included.
    """
    try:
        session = await get_session(session_id, request.user)
        refused = await _branch_refusal(session, request.data)
        if refused is not None:
            refused_status, body = refused
            return Response(body, status=refused_status)
        refusal = await _apply_narrowed_approval(session, request.user, request.data)
        if refusal is not None:
            return Response({"error": refusal}, status=status.HTTP_400_BAD_REQUEST)
        turn = TurnRequest.parse(request.data)
        outcome = await run_chat_turn(session=session, user=request.user, request=turn)
    except TurnError as exc:
        return _turn_error_response(exc)

    return Response({
        "user_message": await serialize_message(outcome.user_message),
        "ai_response": await serialize_message(outcome.assistant_message),
        "path_version": outcome.path_version,
    })


@csrf_exempt
async def send_message_stream(request, session_id: str):
    """
    Send a message and stream the turn as server-sent events.

    Emits `status`, `thinking_chunk`, `content_chunk`, `agent_trace`,
    `sources_update`, `images_update`, `videos_update`, `html_artifact`,
    `ask_permission` and a final `done`; `error` on failure.

    The response is only a view of the run: the turn is owned by `runs` and
    keeps going if this connection drops. Re-attach with `attach_message_stream`
    after a reload; `stop_message_stream` is the only thing that ends it early.
    """
    user = await authenticate(request)
    if user is None:
        return unauthenticated()

    # A send while this session is already answering would interleave two
    # transcripts. It used to attach to the turn in flight, which showed the
    # send as accepted and then dropped its text, because the message was never
    # stored (C9, including the window right after Stop while the partial answer
    # is still being saved). Refuse it with the reason, so the composer keeps the
    # text and the person can send again once the reply has ended. Following a
    # turn that is already running is the attach endpoint's job.
    live = runs.get(session_id)
    if live is not None and live.status == "running":
        return JsonResponse({
            "error": "This chat is still answering. Wait for the reply, or stop it, then send again.",
            "code": "turn_in_progress",
        }, status=409)

    payload = json_body(request)

    # A branch is checked before the stream starts: a malformed one, or a
    # path another tab has moved past, is a plain answer, not an error frame.
    if isinstance(payload, dict) and payload.get("branch") is not None:
        try:
            branch_session = await get_session(session_id, user)
        except TurnError as exc:
            return JsonResponse({"error": str(exc)}, status=404)
        refused = await _branch_refusal(branch_session, payload)
        if refused is not None:
            refused_status, body = refused
            return JsonResponse(body, status=refused_status)

    # A narrowed or edited approval is refused before the stream starts, so
    # the client gets a plain 400 it can show on the card instead of a dead turn.
    if _checked_approval_requested(payload):
        session = await get_session(session_id, user)
        refusal = await _apply_narrowed_approval(session, user, payload)
        if refusal is not None:
            return JsonResponse({"error": refusal}, status=400)

    async def work(sink) -> None:
        try:
            session = await get_session(session_id, user)
            outcome = await run_chat_turn(
                session=session,
                user=user,
                request=TurnRequest.parse(payload),
                sink=sink,
            )
        except TurnError as exc:
            record = await _record_failed_turn(session_id, user, str(exc))
            error = {"message": str(exc), "ai_response": record}
            if exc.code:
                error["code"] = exc.code
            await sink(Event.ERROR, error)
            return
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — reported in words, kept as a record
            logger.exception("[Run] Turn failed for session %s", session_id)
            record = await _record_failed_turn(session_id, user, runs.UNEXPECTED_FAILURE)
            await sink(Event.ERROR, {"message": runs.UNEXPECTED_FAILURE, "ai_response": record})
            if (run := runs.get(session_id)) is not None:
                runs.finish(run, "error", str(exc))
            return

        await sink(Event.DONE, {
            "user_message": await serialize_message(outcome.user_message),
            "ai_response": await serialize_message(outcome.assistant_message),
            "path_version": outcome.path_version,
        })

    return stream_response(runs.start(session_id, user.id, work))


async def _record_failed_turn(session_id: str, user, error: str) -> dict | None:
    """Keep a failed turn in the transcript, as a session record (H-187).

    Only for a turn that got as far as saving the person's message: a turn
    refused before that (preflight, the sanitizer) saved nothing, and the
    client already takes the message back out. What had streamed and the plan
    as it stood are kept with the error. Returns the serialized message for
    the error frame, or None. Never raises: the error frame must still go out.
    """
    try:
        run = runs.get(session_id)
        if run is None or runs.turn_user_message_id(run) is None:
            return None
        session = await get_session(session_id, user)
        message = await persist_interrupted_answer(
            session, user, runs.partial_answer(run), runs.last_plan(run),
            failure=error,
        )
        return await serialize_message(message) if message is not None else None
    except Exception:  # noqa: BLE001
        logger.warning("[Run] Could not record the failed turn for %s", session_id,
                       exc_info=True)
        return None


@csrf_exempt
async def attach_message_stream(request, session_id: str):
    """
    Re-attach to a turn already running for this session.

    How a reload recovers: the transcript is fetched as usual, then this
    replays every frame the turn has emitted and follows it live, so the
    half-written answer paints in exactly as if the page had never left. A
    `from` in the body skips frames the caller already has.

    Closing the stream with no frames means there is no run to attach to — the
    answer is in the database and the transcript already carries it.
    """
    user = await authenticate(request)
    if user is None:
        return unauthenticated()

    run = runs.get(session_id)
    if run is None or run.user_id != user.id:
        return empty_stream()

    from_index = json_body(request).get("from")
    return stream_response(run, from_index if isinstance(from_index, int) else 0)


async def _stop_turn_workers(session, user, run) -> None:
    """Stop the detached runs the stopped turn started. Never raises."""
    import time

    from datetime import timedelta

    from django.utils import timezone

    from chat.tools.tasks import stop_turn_runs

    try:
        since = None
        message_id = runs.turn_user_message_id(run)
        if message_id is not None:
            since = await (ChatMessage.objects.filter(pk=message_id)
                           .values_list("created_at", flat=True).afirst())
        if since is None:
            since = timezone.now() - timedelta(seconds=time.monotonic() - run.started_at)
        await stop_turn_runs(user.id, str(session.id), since)
    except Exception:  # noqa: BLE001 — the stop itself must still answer
        logger.exception("[Stop] Could not stop the workers of %s", session.id)


def live_run_count(session, user) -> int:
    """The live turn (0 or 1) plus the runs this chat started that are still going."""
    from agents.agent.runtime import LIVE_RUN_STATUSES
    from logs.models import ExecutionLog

    key = str(session.id)
    turn = runs.get(key)
    turn_live = 1 if turn is not None and turn.status == "running" and turn.user_id == user.id else 0
    delegated = ExecutionLog.objects.filter(
        user=user, chat_session=session, status__in=LIVE_RUN_STATUSES).count()
    return turn_live + delegated


async def stop_chat_work(session, user) -> None:
    """Stop everything running in a chat and withdraw what it waits on (C10).

    Used before the chat is deleted: the live turn is cancelled the way Stop
    cancels it, every run the chat started is stopped through the same door,
    every pending approval of those runs is withdrawn, and the checkpoints of
    the chat's own turn are dropped. Never raises for one run: the delete must
    still happen.
    """
    from agents.models import HITLRequest
    from django.utils import timezone

    from .turn.agent import forget_thread

    key = str(session.id)
    run = runs.get(key)
    if run is not None and run.user_id == user.id and run.status == "running":
        try:
            if await runs.stop(key, user.id) is not None:
                # Whoever is attached sees the turn close, as on Stop.
                await run.emit(Event.DONE, ai_response=None, stopped=True)
                runs.finish(run, "stopped")
        except Exception:  # noqa: BLE001 — the delete must still happen
            logger.exception("[Delete] Could not stop the live turn of %s", key)
    try:
        await _stop_delegated_runs(session, user)
    except Exception:  # noqa: BLE001
        logger.exception("[Delete] Could not stop the runs of %s", key)
    await HITLRequest.objects.filter(
        execution__chat_session=session, status="pending",
    ).aupdate(status="cancelled", responded_at=timezone.now())
    thread_ids = {key}
    try:
        thread_ids.add(await paused_thread_id(session))
    except Exception:  # noqa: BLE001 — no stamped thread: the session id covers it
        pass
    for thread_id in thread_ids:
        await forget_thread(thread_id)


@csrf_exempt
async def stop_message_stream(request, session_id: str):
    """
    Stop the turn running for this session — the one thing that cancels work.

    Whatever was streamed before the stop is persisted as the answer, flagged
    `interrupted`, so the transcript keeps the partial reply rather than losing
    the turn. Everyone still attached gets the closing `done` frame.
    """
    user = await authenticate(request)
    if user is None:
        return JsonResponse({"detail": "Authentication required."}, status=401)

    run = await runs.stop(session_id, user.id)
    if run is None:
        return JsonResponse({"detail": "No turn is running for this chat."}, status=404)

    message = None
    try:
        session = await get_session(session_id, user)
        # The stop is written on the chat before anything else, so a send this
        # chat (or a worker it started) queued in the send window is cancelled
        # when its timer fires. The run registry cannot carry it: the next turn
        # on this chat replaces the entry, and a restart empties it.
        from django.utils import timezone

        await ChatSession.objects.filter(pk=session.pk).aupdate(stopped_at=timezone.now())
        # Both stop implementations survive the merge, scoped one first:
        # _stop_turn_workers cancels the runs this turn started (depth-ordered,
        # C7); _stop_delegated_runs then sweeps every run still live on this
        # chat through the Run view's door (sprint follow-up 2). Each filters
        # to live statuses only, so the second pass finds nothing the first
        # already stopped.
        await _stop_turn_workers(session, user, run)
        await _stop_delegated_runs(session, user)
        message = await persist_interrupted_answer(
            session, user, runs.partial_answer(run), runs.last_plan(run)
        )
    except TurnError:
        logger.warning("[Stop] Session %s vanished mid-turn", session_id)

    serialized = await serialize_message(message) if message is not None else None
    await run.emit(Event.DONE, ai_response=serialized, stopped=True)
    runs.finish(run, "stopped")
    try:
        from logs.signals_api import record_signal
        from asgiref.sync import sync_to_async as _sta

        await _sta(record_signal)(user.id, 'cancelled', session_id=session_id,
                                  detail={'after_ms': 0})
    except Exception:  # noqa: BLE001
        pass

    return JsonResponse({"stopped": True, "ai_response": serialized})


async def _stop_delegated_runs(session, user) -> None:
    """Stop every run this chat delegated that is still going.

    Through the same door the Run view's stop uses (`cancel_agent_run`, with
    the detached-code-worker fallback `run_cancel` applies), never a second
    way of closing a run. A run that refuses both — a delegated worker whose
    parent is another run, still going elsewhere — is left to that parent or
    to recovery, and is logged: stopping the chat must not fail because one
    worker could not be reached. Never raises.
    """
    from agents.agent.runtime import CannotCancel, cancel_agent_run
    from logs.models import ExecutionLog

    logs = [log async for log in ExecutionLog.objects.filter(
        user=user, chat_session=session,
        status__in=('running', 'pending', 'paused'),
    ).order_by('-started_at')]
    for log in logs:
        try:
            await cancel_agent_run(log)
            continue
        except CannotCancel:
            pass
        except Exception:  # noqa: BLE001 — one worker must not strand the stop
            logger.warning('[Stop] stopping delegated run %s failed', log.execution_id,
                           exc_info=True)
            continue
        # Detached code workers run in their own spawned task, so stopping
        # them alone is safe (the Run view's fallback, `stop_task`'s door);
        # a paused worker's close is the same door's paused branch.
        try:
            from agents.agent import tasks as _code_tasks
            from chat.tools.tasks import _cancel_detached

            await _cancel_detached(log)
            _code_tasks.finish_execution(
                str(log.execution_id), status='cancelled', error='Chat stopped.')
        except Exception:  # noqa: BLE001 — logged, never raised into the stop
            logger.warning(
                '[Stop] delegated run %s could not be stopped from the chat; '
                'it will end on its own or be closed by recovery',
                log.execution_id, exc_info=True)


@csrf_exempt
async def steer_message_stream(request, session_id: str):
    """
    Say something to a turn that is already running.

    Not a second turn: `runs.start` would attach to the live one anyway, and
    two turns on one session interleave their frames into a single transcript.
    The message goes in the mailbox and the running graph picks it up at its
    next tool boundary — same run, same log, one continuous stream.

    404 when nothing is running, because "your message was delivered" and "your
    message went nowhere" must not look the same to the client.
    """
    from .turn import steering

    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    user = await authenticate(request)
    if user is None:
        return JsonResponse({"detail": "Authentication required."}, status=401)

    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, TypeError):
        body = {}

    # A mode chosen before the run cannot answer a question raised during it:
    # `autonomy` rides the same mailbox, stands for the rest of the run, and
    # needs no running turn to be set — it applies at the next tool boundary,
    # or the next turn if none is running. `plan` is refused: the toolbox is
    # already built, so it could only gate, not withdraw.
    if body.get('autonomy') is not None:
        level = str(body.get('autonomy') or '').strip().lower()
        if level not in ('ask', 'auto', 'full', 'review'):
            return JsonResponse(
                {"detail": "Autonomy must be ask, auto, full or review mid-run."},
                status=400,
            )
        try:
            session = await get_session(session_id, user)
        except Exception:  # noqa: BLE001 — TurnError means not yours / not real
            return JsonResponse({"detail": "No such chat."}, status=404)
        steering.set_autonomy(str(session.id), level)
        return JsonResponse({"autonomy": level})

    run = runs.get(session_id)
    if run is None or run.status != "running" or run.user_id != user.id:
        return JsonResponse(
            {"detail": "No turn is running for this chat."}, status=404,
        )

    message = str(body.get("message") or "").strip()
    if not message:
        return JsonResponse({"detail": "A message is required."}, status=400)

    if not steering.post(session_id, message):
        return JsonResponse({"detail": "A message is required."}, status=400)

    stats = steering.stats(session_id)
    try:
        from logs.signals_api import record_signal
        from asgiref.sync import sync_to_async as _sta

        await _sta(record_signal)(user.id, 'steered', session_id=session_id,
                                  detail={'chars': len(message),
                                          'queued': stats.get('queued', 0)})
    except Exception:  # noqa: BLE001
        pass
    return JsonResponse({"steered": True, **stats})


@sync_api_view(["GET"])
@permission_classes([IsAuthenticated])
def active_runs(request):
    """
    Session ids with a turn still running, so a freshly loaded page knows which
    conversations to re-attach to and which to mark as still working.
    """
    return Response({"active": runs.active_keys(request.user.id)})


@sync_api_view(["GET"])
@permission_classes([IsAuthenticated])
def session_context(request, session_id: str):
    """
    What the assistant sees in this conversation: the system prompt and user
    memory, the notes file and task index, the messages the next turn would
    replay, the current plan, token counts per part and the prompt-cache hit
    rate. Built by `chat/turn/context_view.py` from the turn's own functions.
    """
    from chat.turn import context_view

    try:
        session = (ChatSession.objects.select_related('user', 'notes_document')
                   .filter(id=UUID(session_id), user=request.user).first())
    except (ValueError, TypeError):
        return Response({"error": "Invalid session id."}, status=400)
    if session is None:
        return Response({"error": "Chat session not found."}, status=404)
    return Response(context_view.describe(session))


# ── Deleting messages ────────────────────────────────────────────────────────

@sync_api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_message(request, session_id: str, message_id: int):
    """
    Cut the conversation at a message, or hard-delete one message.

    `?rewind=true` / `?rewind_after=true` now *cut* instead of deleting
    (plan Phase 2): the cut messages become inactive versions, kept until
    the user deletes that version for good (Phase 5). Installed older apps
    keep the same answer shape. `kept` names the pinned agent results in
    the cut range, which stay active on every version (D6). A plain DELETE
    still hard-deletes one message (children take its parent), and a
    session record alone is still a 409 (H-187) — except that a failed or
    stopped reply now belongs to its version instead of staying on screen
    above a retry (D6, named in the plan's design-history entry).
    """
    from chat.turn import versions as version_engine

    try:
        session = ChatSession.objects.filter(id=UUID(session_id), user=request.user).first()
    except (ValueError, TypeError):
        return Response({"error": "Invalid session id."}, status=400)

    if session is None:
        return Response({"error": "Chat session not found."}, status=404)

    message = get_object_or_404(
        ChatMessage.all_objects, id=message_id, session=session)
    rewinding = (request.query_params.get("rewind", "").lower() == "true"
                 or request.query_params.get("rewind_after", "").lower() == "true")
    if message.is_record and not rewinding:
        return Response(
            {"error": "This is a record of what happened in the conversation, and it is kept."},
            status=status.HTTP_409_CONFLICT)

    def flag(name: str) -> bool:
        return request.query_params.get(name, "").lower() == "true"

    if not rewinding:
        version_engine.delete_one(session, message.id)
        return Response({"status": "Message deleted."},
                        status=status.HTTP_204_NO_CONTENT)

    run = runs.get(str(session.id))
    if run is not None and run.status == "running":
        return Response({"error": "The chat is answering.", "code": "turn_in_progress"},
                        status=status.HTTP_409_CONFLICT)
    keep_at = 'through' if flag("rewind_after") else 'before'
    # Pinned results in the range stay active; name them as the old route
    # named the records it kept.
    lo = ('id__gt' if keep_at == 'through' else 'id__gte')
    kept = [m.id for m in ChatMessage.all_objects.filter(session=session)
            .filter(**{lo: message_id})
            if (m.metadata or {}).get('delegated_run')]
    version_engine.cut(session, message.id, keep_at=keep_at, check_live=True)
    if kept:
        return Response({"status": "Conversation rewound.", "kept": kept},
                        status=status.HTTP_200_OK)
    return Response({"status": "Conversation rewound."},
                    status=status.HTTP_204_NO_CONTENT)


@sync_api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
def session_path(request, session_id: str):
    """Switch the active conversation version (POST) or permanently delete an inactive one (DELETE)."""
    from chat.turn import versions as version_engine

    try:
        session = ChatSession.objects.filter(id=UUID(session_id), user=request.user).first()
    except (ValueError, TypeError):
        return Response({"error": "Invalid session id."}, status=400)
    if session is None:
        return Response({"error": "Chat session not found."}, status=404)

    if request.method == "DELETE":
        raw_id = request.query_params.get("message_id") or request.data.get("message_id")
        try:
            msg_id = int(raw_id)
        except (TypeError, ValueError):
            return Response({"error": "message_id must be an integer."}, status=400)
        try:
            deleted = version_engine.delete_version(session, msg_id)
        except ChatMessage.DoesNotExist:
            return Response({"error": "Version not found."}, status=404)
        except version_engine.VersionActive:
            return Response({"error": "Cannot delete the version you are viewing."}, status=409)
        return Response({"deleted": deleted}, status=status.HTTP_200_OK)

    to_id = request.data.get("to")
    if not isinstance(to_id, int) or isinstance(to_id, bool):
        return Response({"error": "to must be a message id integer."}, status=400)
    raw_pv = request.data.get("path_version")
    pv = None
    if raw_pv is not None:
        if not isinstance(raw_pv, int) or isinstance(raw_pv, bool):
            return Response({"error": "path_version must be an integer."}, status=400)
        pv = raw_pv
    try:
        new_pv = version_engine.switch(session, to_id, path_version=pv, check_live=True)
    except ChatMessage.DoesNotExist:
        return Response({"error": "Message not found."}, status=404)
    except version_engine.PathChanged:
        return Response(
            {"error": "The conversation changed in another tab.", "code": "path_changed"},
            status=status.HTTP_409_CONFLICT,
        )
    except version_engine.TurnInProgress:
        return Response(
            {"error": "The chat is answering.", "code": "turn_in_progress"},
            status=status.HTTP_409_CONFLICT,
        )
    session.refresh_from_db()
    serializer = ChatSessionSerializer(session, context={"request": request})
    return Response({"path_version": new_pv, "messages": serializer.data["messages"]})


# ── Ticking a plan step by hand ──────────────────────────────────────────────

@sync_api_view(["POST"])
@permission_classes([IsAuthenticated])
def set_plan_step(request, session_id: str, message_id: int):
    """Mark one step of a saved reply's plan done, or open it again.

    The person is the judge of whether the work is finished: a step the agent
    left open (it stopped, failed, or simply never ticked it) is theirs to
    close, and one ticked by mistake is theirs to reopen. Body: `text` (the
    step, exactly as shown) and `done` (bool). The change is a new plan
    revision marked `by: user`, so the history shows who ticked it. Only a
    turn that has ended can be edited: a running one owns its plan.
    """
    from .turn import todos as plan

    try:
        session = ChatSession.objects.filter(id=UUID(session_id), user=request.user).first()
    except (ValueError, TypeError):
        return Response({"error": "Invalid session id."}, status=400)
    if session is None:
        return Response({"error": "Chat session not found."}, status=404)
    message = get_object_or_404(ChatMessage, id=message_id, session=session,
                                role="assistant")

    text = str(request.data.get("text") or "").strip()
    done = request.data.get("done")
    if not text or not isinstance(done, bool):
        return Response({"error": "Send the step's `text` and `done` (true or false)."},
                        status=400)

    live = runs.get(str(session.id))
    if live is not None and live.status == "running":
        return Response({"error": "This chat is still working. Wait for the reply to end."},
                        status=409)

    meta = dict(message.metadata or {})
    items = plan.normalize(meta.get("todos"))
    match = next((i for i, item in enumerate(items) if item["text"] == text), None)
    if match is None:
        return Response({"error": "That step is not in this reply's plan."}, status=404)

    item = dict(items[match])
    item["status"] = plan.DONE if done else plan.OPEN
    if done:
        # A note on an unfinished step ("not finished when the reply ended")
        # stops being true once the person says it is done.
        item.pop("note", None)
    items[match] = item
    meta["todos"] = items
    revision = plan.record_revision(meta, items)
    if revision is not None:
        meta["todo_history"][-1]["by"] = "user"
    message.metadata = meta
    message.save(update_fields=["metadata"])
    return Response({"todos": items, "todo_history": meta.get("todo_history") or []})


# ── File upload ──────────────────────────────────────────────────────────────

@sync_api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
@throttle_classes([UserRateThrottle, UploadThrottle])
def upload_file(request, session_id: str):
    """Attach a file to a session, extracting its text for context and RAG."""
    try:
        session = ChatSession.objects.filter(id=UUID(session_id), user=request.user).first()
    except (ValueError, TypeError):
        return Response({"error": "Invalid session id."}, status=400)

    if session is None:
        return Response({"error": "Chat session not found."}, status=404)

    upload = request.FILES.get("file")
    if not upload:
        return Response({"error": "No file provided."}, status=400)

    # The same door the file library uses: size, executables, zip bombs. This
    # route had none of them — only nginx's 55 MB body limit stood in front of
    # a whole-file read into memory.
    from django.core.exceptions import ValidationError

    from inference import indexing, quota
    from inference.utils import validate_file_upload

    try:
        validate_file_upload(upload)
    except ValidationError as exc:
        return Response({"error": "; ".join(exc.messages)}, status=400)
    if ChatAttachment.objects.filter(session=session).count() >= MAX_ATTACHMENTS_PER_SESSION:
        return Response(
            {"error": f"This chat already holds {MAX_ATTACHMENTS_PER_SESSION} files, "
                      f"which is the limit. Start a new chat to attach more."},
            status=400,
        )
    try:
        quota.check(request.user, upload.size)
    except quota.QuotaExceeded as exc:
        return Response({"error": str(exc), "code": "STORAGE_FULL"}, status=exc.status)

    file_type = attachments.classify_file(upload.name)
    data = upload.read()
    upload.seek(0)
    # A scanned PDF's pages are read from their pictures here (`inference/ocr.py`),
    # bounded by its page, token and time caps, so the upload returns with text
    # the turn's injection checks can read. A page left unread keeps the
    # attachment `scan_incomplete`, and a turn sending it raw starts tainted.
    text, text_complete = attachments.extract_text_checked(
        data, file_type, user_id=request.user.id)

    # Every upload gets a Document row: the file library is the single source
    # of truth for bytes + extracted text, and the attachment points at it —
    # at the row *and* at its file, so the bytes are stored once. Images and
    # formats with no reader still get the row (status `stored`) so the file
    # is kept, listed and re-readable rather than living only on the chat row.
    try:
        document = attachments.store_document(request.user, upload, text)
    except Exception:
        logger.exception("[Upload] Document store failed for %s", upload.name)
        document = None
        upload.seek(0)

    attachment = ChatAttachment.objects.create(
        session=session,
        # With no document the attachment keeps its own copy, as it used to.
        # A name, not a second save: the field then points at the same file.
        file=document.file.name if document is not None else upload,
        filename=upload.name,
        file_type=file_type,
        file_size=upload.size,
        extracted_text=text[:DOCUMENT_EXTRACT_CAP],
        is_large_file=len(text) > IS_LARGE_FILE_THRESHOLD,
        scan_incomplete=attachments.scan_is_incomplete(
            file_type, text, complete=text_complete),
        inference_document=document,
    )
    if document is not None:
        # Text-bearing types are chunked + embedded on the bounded queue.
        indexing.index_document(document.id)

    preview = (
        f"\n\nContext summary ({len(text)} chars):\n{text[:LARGE_FILE_PREVIEW_LENGTH]}..."
        if text else ""
    )
    # The VFS path is the reference the agent works with: `read_file`,
    # `find_files` and `run_python_on_files` all address `/Chat/<name>`, and
    # `read_attachment_text` reaches the same bytes by attachment id. Both
    # are stored on the marker message so history enrichment and the file
    # tools agree about where the file lives.
    vfs_path = f"/Chat/{upload.name}"
    marker = ChatMessage.objects.create(
        session=session,
        role="system",
        content=(
            f"📎 File uploaded: **{upload.name}** ({file_type}, {upload.size} bytes)"
            f"\nWorking file: `{vfs_path}` — the agent works with this file here."
            f"{preview}"
        ),
        message_type="system",
        metadata={
            "attachment_id": str(attachment.id),
            "file_type": file_type,
            "has_extracted_text": bool(text),
            "vfs_path": vfs_path,
            "document_id": getattr(attachment.inference_document, 'id', None),
            "filename": upload.name,
        },
    )

    return Response({
        "attachment": ChatAttachmentSerializer(attachment).data,
        "attachment_id": str(attachment.id),
        "document_id": getattr(attachment.inference_document, 'id', None),
        "vfs_path": vfs_path,
        "filename": upload.name,
        "file_type": file_type,
        "message_id": marker.id,
        "extracted_text_length": len(text),
        "message": f'File "{upload.name}" uploaded successfully.',
    })


# ── Voice input ──────────────────────────────────────────────────────────────

class TranscribeThrottle(UserRateThrottle):
    scope = "transcribe"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser])
@throttle_classes([TranscribeThrottle])
async def transcribe_clip(request):
    """Turn one recorded clip from the chat mic into text.

    Transport only, and deliberately not a turn: the text comes back to the
    composer, where the person reads and edits it before sending — a misheard
    word sent straight to the agent would be acted on. Nothing is stored; the
    clip lives only as long as this request.
    """
    from django.conf import settings

    from voice.stt import STTError, audio_format, stt_available, transcribe

    if not stt_available():
        return Response(
            {"error": "Voice input is not set up on this server.", "code": "stt_unavailable"},
            status=503,
        )
    upload = request.FILES.get("audio")
    if not upload:
        return Response({"error": "No audio was sent."}, status=400)
    if upload.size > settings.STT_MAX_UPLOAD_BYTES:
        return Response({"error": "That recording is too long. Keep it under two minutes."},
                        status=413)
    if audio_format(upload.name) is None:
        return Response({"error": "That audio format is not supported."}, status=400)
    language = str(request.data.get("language") or "").strip()[:12]
    try:
        result = await transcribe(upload.read(), upload.name, language=language)
    except STTError as exc:
        return Response({"error": str(exc)}, status=502)
    return Response({
        "text": result.get("text") or "",
        "language": result.get("language") or "",
        "duration_s": result.get("duration_s") or 0,
    })


class SpeakThrottle(UserRateThrottle):
    scope = "speak"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([SpeakThrottle])
async def speak_text(request):
    """Speak one reply's text, for the composer's speaker button.

    Transport only, like `transcribe_clip`'s mirror image: nothing is saved to
    the workspace and no spend is recorded here — that is what the
    `text_to_speech` agent tool is for. This is the ad-hoc "read this back to
    me" path, and it degrades on the client to the browser's own voice when
    no engine is configured here (503).
    """
    import base64

    from voice.tts import TTS_MAX_CHARS, TTSError, synthesize, tts_available

    if not tts_available():
        return Response(
            {"error": "Voice output is not set up on this server.", "code": "tts_unavailable"},
            status=503,
        )
    text = str(request.data.get("text") or "").strip()
    if not text:
        return Response({"error": "No text was sent."}, status=400)
    if len(text) > TTS_MAX_CHARS:
        return Response(
            {"error": f"That is {len(text):,} characters; one call speaks at most "
                      f"{TTS_MAX_CHARS:,}. Split it into parts."},
            status=400,
        )
    voice = str(request.data.get("voice") or "").strip()
    model = str(request.data.get("model") or "").strip()
    from django.contrib.auth import get_user_model

    user = await get_user_model().objects.select_related("profile").filter(
        id=request.user.id).afirst()
    try:
        data, ext = await synthesize(text, voice, model, user=user)
    except TTSError as exc:
        return Response({"error": str(exc)}, status=502)
    return Response({
        "audio_base64": base64.b64encode(data).decode("ascii"),
        "format": ext,
    })


# ── Direct tool execution ────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
async def execute_tool_view(request):
    """
    Run a single tool directly, for UI affordances that bypass the agent.

    Sensitive tools are refused here: they are gated by human approval inside
    the agent loop, and reaching them through this endpoint would be a way
    around that gate rather than a shortcut to it.

    "Sensitive" means the same thing here as it does in the loop, which is why
    this asks `chat.permissions` rather than only checking the name list. The
    list holds built-ins; a credentialed MCP write is not on it and was reachable
    through this endpoint with no gate at all — the loop would have paused for
    exactly the call this endpoint ran.
    """
    from chat.tools import permissions
    from .tools import SENSITIVE_TOOLS, execute_tool

    name = request.data.get("tool")
    args = request.data.get("args")

    if not name:
        return Response({"error": "'tool' is required."}, status=400)
    if not isinstance(args, dict):
        return Response({"error": "'args' must be an object."}, status=400)

    context = {"user_id": request.user.id}
    if name in SENSITIVE_TOOLS or await permissions.default_policy(name, args, context):
        return Response(
            {
                "error": "This tool requires human approval and cannot be run directly.",
                "status": "blocked",
            },
            status=403,
        )

    try:
        raw = await execute_tool(name, args, context)
    except Exception as exc:
        logger.exception("[Tools] Direct execution of %s failed", name)
        return Response({"error": str(exc)}, status=500)

    try:
        return Response(json.loads(raw))
    except (json.JSONDecodeError, TypeError):
        return Response({"result": raw})
