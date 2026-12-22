"""
Guest (unauthenticated) chat endpoints.

Keeps the heavy authenticated chat pipeline untouched. Guests get:
  - One owner: the shared guest Django user (see chat/guest.py).
  - One provider — OpenRouter — and only its free models (the registry's
    `is_free` rows, via `runtime.guest_free_models`). Guests pick among them
    (`GET guest/models/`); a paid model named in any request is refused
    before the platform key is spent, because that key is who pays.
  - Plain chat only — no file uploads, workflow suggestions, KB / RAG, MCP,
    or canvas-agent routing. Web search and code execution are out of scope
    for the guest agentic loop; visitors must log in to use those.
  - No conversation memory – guest chats do not remember previous turns.
    Memory (history + searchable recall) is only for logged-in users.
  - IP-based rate limits via the three GuestChat* throttle classes.
  - A 200K token (input + output) budget enforced before the upstream call.
"""
from __future__ import annotations

import json
import logging
from uuid import UUID

from asgiref.sync import sync_to_async
from django.http import StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import (
    api_view as sync_api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from core.http.throttling import (
    GuestChatDayThrottle,
    GuestChatHourThrottle,
    GuestChatMinuteThrottle,
)

from .runtime import (
    GUEST_FAILURE_MESSAGE,
    GUEST_PREFERRED_MODEL,
    GUEST_PROVIDER,
    fits_token_budget,
    get_guest_user,
    guest_free_models,
    resolve_guest_model,
    stream_guest_chat,
)
from chat.models import ChatMessage, ChatSession
from chat.serializers import ChatMessageSerializer, ChatSessionSerializer

logger = logging.getLogger(__name__)

GUEST_THROTTLES = [GuestChatMinuteThrottle, GuestChatHourThrottle, GuestChatDayThrottle]
GUEST_SYSTEM_PROMPT = (
    "You are AIAAS Guest Chat, a helpful AI assistant running on a free "
    "OpenRouter model. "
    "Answer concisely. Use Markdown when helpful. "
    "If the user asks about features that require a login (file uploads, workflows, "
    "knowledge base, integrations, canvas help-agent), explain that they need to log "
    "in to access those, but still answer plain questions directly."
)

#: Refusal for a guest naming anything but a free OpenRouter model. One
#: sentence, reused by create and stream so the two doors agree.
NOT_FREE_DETAIL = (
    "Guest chat can only use free OpenRouter models. Pick a free model, or log in."
)
HISTORY_TURNS_FOR_GUEST = 10  # last N messages included in the context


@sync_api_view(["GET"])
@permission_classes([AllowAny])
def list_guest_models(request):
    """The free OpenRouter models a guest may pick, preferred first.

    Public on purpose — the picker is unauthenticated — and deliberately not
    under the guest chat throttles: reading the list must not spend any of a
    visitor's message budget. On an unseeded registry the preferred router
    is listed alone, matching what `resolve_guest_model` allows there.
    """
    models = [
        {
            "name": m.name,
            "value": m.value,
            "description": m.description,
            "is_free": True,
            "context_window": m.context_window,
            "supports_image_input": m.supports_image_input,
        }
        for m in guest_free_models()
    ]
    if not models:
        models = [{
            "name": "Free Models Router",
            "value": GUEST_PREFERRED_MODEL,
            "description": "",
            "is_free": True,
            "context_window": 0,
            "supports_image_input": False,
        }]
    return Response({
        "provider": GUEST_PROVIDER,
        "preferred": models[0]["value"],
        "models": models,
    })


@sync_api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes(GUEST_THROTTLES)
def create_guest_session(request):
    """Create a new ChatSession owned by the shared guest user."""
    from .runtime import get_guest_user_sync

    title = (request.data.get("title") or "New Chat").strip()[:255] or "New Chat"
    guest = get_guest_user_sync()

    # A guest may name a free model to start on; naming anything else is
    # refused, never silently replaced — the session must not claim a model
    # the stream door would then refuse (or worse, honour on the platform key).
    requested_provider = (request.data.get("llm_provider") or "").strip()
    requested_model = (request.data.get("llm_model") or request.data.get("model") or "").strip()
    model = resolve_guest_model(requested_model)
    if (requested_model and model is None) or (requested_provider and requested_provider != GUEST_PROVIDER):
        return Response({"detail": NOT_FREE_DETAIL}, status=status.HTTP_400_BAD_REQUEST)

    session = ChatSession.objects.create(
        user=guest,
        title=title,
        llm_provider=GUEST_PROVIDER,
        llm_model=model,
        intent="chat",
        system_prompt=GUEST_SYSTEM_PROMPT,
        memory_enabled=False,
    )
    return Response(ChatSessionSerializer(session).data, status=status.HTTP_201_CREATED)


@sync_api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes(GUEST_THROTTLES)
def get_guest_session(request, session_id):
    """Fetch a guest-owned session by UUID. 404 for sessions owned by real users."""
    from .runtime import get_guest_user_sync

    try:
        session_uuid = UUID(str(session_id))
    except (TypeError, ValueError):
        return Response({"detail": "Invalid session id"}, status=status.HTTP_400_BAD_REQUEST)

    guest = get_guest_user_sync()
    session = ChatSession.objects.filter(id=session_uuid, user=guest).first()
    if not session:
        return Response({"detail": "Not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(ChatSessionSerializer(session).data)


@csrf_exempt
async def guest_send_message_stream(request, session_id: str):
    """
    SSE streaming endpoint for guest chat.
    Emits events compatible with the existing StandaloneChat frontend:
        status, content_chunk, thinking_chunk, done, error
    """
    # Manual throttling — DRF decorators don't bind cleanly to bare async views.
    if request.method != "POST":
        return _error_response("Method not allowed", http_status=405)

    throttle_failure = await sync_to_async(_check_guest_throttles)(request)
    if throttle_failure is not None:
        return throttle_failure

    try:
        req_data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error_response("Invalid JSON body", http_status=400)

    content = (req_data.get("content") or "").strip()
    if not content:
        return _error_response("Content is required", http_status=400)

    guest = await get_guest_user()

    try:
        session_uuid = UUID(str(session_id))
    except (TypeError, ValueError):
        return _error_response("Invalid session id", http_status=400)

    session = await ChatSession.objects.filter(id=session_uuid, user=guest).afirst()
    if not session:
        return _error_response("Chat session not found", http_status=404)

    # Which free model this turn runs on, resolved per request:
    #   - a model named in the body wins, but only if guest-free — a paid one
    #     is refused here, before any upstream call on the platform key;
    #   - otherwise the session's own model, if it is still guest-free (an
    #     ongoing conversation keeps its model, and old clients that send no
    #     model keep working);
    #   - otherwise the preferred free router / first free model, and the
    #     session row is corrected to match, so the row never claims a model
    #     that is not the one answering (a pre-free-model row named the old
    #     NVIDIA pin; it lands on the router, not on a new pin).
    requested_model = (req_data.get("llm_model") or req_data.get("model") or "").strip()
    session_model = session.llm_model if session.llm_provider == GUEST_PROVIDER else ""
    resolved_model = await sync_to_async(resolve_guest_model)(requested_model, fallback=session_model)
    if requested_model and resolved_model is None:
        return _error_response(NOT_FREE_DETAIL, http_status=400)
    if session.llm_provider != GUEST_PROVIDER or session.llm_model != resolved_model:
        session.llm_provider = GUEST_PROVIDER
        session.llm_model = resolved_model
        await session.asave(update_fields=["llm_provider", "llm_model"])
    # Memory is only for logged-in users – guests always run with memory off.
    # Correct stale rows that were created before this pin.
    if session.memory_enabled:
        session.memory_enabled = False
        await session.asave(update_fields=["memory_enabled"])

    async def event_stream():
        try:
            # Build conversation history (oldest -> newest, last N).
            # Memory is only for logged-in users – guest chats answer from the current message alone.
            history_msgs = []
            if session.memory_enabled:
                async for msg in ChatMessage.objects.filter(session=session).order_by("-created_at")[:HISTORY_TURNS_FOR_GUEST]:
                    history_msgs.append(msg)
                history_msgs.reverse()

            system_prompt = session.system_prompt or GUEST_SYSTEM_PROMPT
            messages = [{"role": "system", "content": system_prompt}]
            for m in history_msgs:
                if m.role in ("user", "assistant"):
                    messages.append({"role": m.role, "content": m.content})
            messages.append({"role": "user", "content": content})

            # Token-budget guard.
            combined_text = "\n".join(m["content"] for m in messages)
            max_output_tokens = 4096
            if not fits_token_budget(combined_text, max_output_tokens):
                yield _sse({"type": "error", "message": "Conversation exceeds the 200K token guest limit. Log in to use larger contexts."})
                return

            # Persist the user message.
            user_msg = await ChatMessage.objects.acreate(
                session=session, role="user", content=content, message_type="chat",
            )
            yield _sse({
                "type": "status", "phase": "thinking",
                "message": f"Talking to {resolved_model}...",
                "user_message_id": user_msg.id,
            })

            # Stream completion.
            accumulated = []
            thinking_accum = []
            had_error = False
            async for chunk in stream_guest_chat(
                messages,
                model=resolved_model,
                max_tokens=max_output_tokens,
            ):
                ctype = chunk.get("type")
                if ctype == "content":
                    text = chunk.get("content") or ""
                    if text:
                        accumulated.append(text)
                        yield _sse({"type": "content_chunk", "content": text})
                elif ctype == "thinking":
                    text = chunk.get("content") or ""
                    if text:
                        thinking_accum.append(text)
                        yield _sse({"type": "thinking_chunk", "content": text})
                elif ctype == "error":
                    had_error = True
                    yield _sse({"type": "error", "message": chunk.get("message") or "Provider error"})
                    break
                elif ctype == "done":
                    break

            final_text = "".join(accumulated).strip() or ("[no response]" if had_error else "")
            if had_error and not final_text:
                return

            ai_msg = await ChatMessage.objects.acreate(
                session=session,
                role="assistant",
                content=final_text,
                message_type="chat",
                metadata={"provider": GUEST_PROVIDER, "model": resolved_model, "guest": True},
            )

            user_payload = await sync_to_async(lambda: ChatMessageSerializer(user_msg).data)()
            ai_payload = await sync_to_async(lambda: ChatMessageSerializer(ai_msg).data)()

            yield _sse({
                "type": "done",
                "user_message": user_payload,
                "ai_response": ai_payload,
            })
        except Exception:  # noqa: BLE001
            logger.exception("Guest stream failure")
            yield _sse({"type": "error", "message": GUEST_FAILURE_MESSAGE})

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


# ----- helpers -----

def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj)}\n\n"


def _error_response(message: str, http_status: int):
    """Return an SSE-shaped error so the frontend's stream parser stays happy."""
    body = _sse({"type": "error", "message": message})
    resp = StreamingHttpResponse(iter([body]), content_type="text/event-stream", status=http_status)
    resp["Cache-Control"] = "no-cache"
    return resp


def _check_guest_throttles(request):
    """Run each guest throttle synchronously; return an SSE error response on hit."""
    for ThrottleCls in GUEST_THROTTLES:
        throttle = ThrottleCls()
        if not throttle.allow_request(request, None):
            wait = throttle.wait() or 60
            return _error_response(
                f"Rate limit exceeded. Try again in {int(wait)}s, or log in for higher limits.",
                http_status=429,
            )
    return None
