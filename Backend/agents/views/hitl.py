"""
Human-in-the-loop: the pending queue and the response that resumes a run.
"""

import logging

from adrf.decorators import api_view
from rest_framework.decorators import permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import HITLRequest
from ..serializers import HITLRequestSerializer

logger = logging.getLogger(__name__)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def pending_hitl_requests(request):
    """Get all pending HITL requests for the user."""
    requests = HITLRequest.objects.filter(
        user=request.user,
        status='pending'
    ).select_related('execution__subagent').order_by('-created_at')
    
    serializer = HITLRequestSerializer(requests, many=True)
    # The frontend reads `.requests` (useHitlPending → getPendingHITL); `pending`
    # is kept as an alias so nothing that already read it breaks.
    return Response({
        'requests': serializer.data,
        'pending': serializer.data,
        'count': len(serializer.data),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
async def respond_to_hitl(request, request_id: str):
    """
    Answer a paused run from the Inbox, and let it carry on.

    Request body:
        - action: 'approve', 'reject', 'answer', 'skip', 'retry'
        - value / response: Response value (for clarification)
        - message: Optional message
        - scope: 'once' | 'session' | 'always' for an approval

    Until this resumed anything, the Inbox was a dead end that looked like a
    working screen: the row was marked answered, 200 came back, the reminder
    ladder stood down — and the run stayed parked on its `interrupt()` with
    nothing left to notice. The view even said so, deferring to
    `agents/{id}/approve/`, which the Inbox has never called.

    So this is the same three steps that route already runs, in the same order
    and through the same functions. It is not a second way to approve: it
    resolves the row into a `(thread_id, call_id)` and then does exactly what
    `agent_approve` / `agent_reject` do, because a second write path is a
    second place for the ownership check and the resume to drift apart.
    """
    from django.utils import timezone

    from agents.agent.spend_cap import SpendCapRefused, is_spend_cap_call

    hitl_request = await HITLRequest.objects.filter(
        request_id=request_id,
        user=request.user,
        status='pending',
    ).select_related('execution__subagent').afirst()
    if hitl_request is None:
        # Also the answer when the live socket got there first. The filter on
        # `status='pending'` is what makes answering twice harmless rather
        # than a second resume of a run that is already going.
        return Response({'error': 'Request not found or already responded'}, status=404)

    action = request.data.get('action', 'approve')
    value = request.data.get('value', request.data.get('response'))
    message = request.data.get('message', '')

    if action in ('approve', 'approved'):
        resolution = 'approved'
    elif action in ('reject', 'rejected', 'stop'):
        resolution = 'rejected'
    else:
        resolution = 'answered'

    # R1: claim the row atomically *before* anything is written to a
    # checkpoint. Two devices answering at once used to both pass the
    # pending filter above, both write the checkpoint, and both resume —
    # the second resume racing the first. One conditional UPDATE wins;
    # the loser gets the same 404 as an already-answered request. A claim
    # is reverted when the checkpoint write refuses (below), so a refused
    # answer stays answerable instead of closing on a decision that
    # never landed.
    now = timezone.now()
    response_body = {'action': action, 'value': value, 'message': message}
    claimed = await HITLRequest.objects.filter(
        pk=hitl_request.pk, status='pending',
    ).aupdate(status=resolution, response=response_body, responded_at=now)
    if not claimed:
        return Response({'error': 'Request not found or already responded'}, status=404)
    hitl_request.status = resolution
    hitl_request.response = response_body
    hitl_request.responded_at = now

    async def _unclaim() -> None:
        await HITLRequest.objects.filter(pk=hitl_request.pk).aupdate(
            status='pending', response={}, responded_at=None)

    # Record the decision in the checkpoint *before* the row is closed, exactly
    # as `agent_approve` does. Both halves are optional: a `clarification` row,
    # or one written before `context_data` carried a thread id, still has to
    # close cleanly rather than 500 on a key that was never there.
    context = hitl_request.context_data or {}
    thread_id = (context.get('thread_id') or '').strip()
    call_id = hitl_request.node_id or context.get('call_id') or ''
    agent = getattr(hitl_request.execution, 'subagent', None)

    try:
        resumable = bool(thread_id and call_id and agent is not None)
        if resumable:
            from chat.turn.agent import ApprovalRefused, approve_tool_call, reject_tool_call

            if resolution == 'approved' and is_spend_cap_call(call_id):
                # A run paused at its spend cap: "approve" means raise the cap.
                # Its own answer (a number or unlimited), defaulting to the
                # cap the pause offered. Refused values leave the row pending.
                from agents.agent.spend_cap import SUGGESTED, decide, parse_cap

                has_value = 'value' in request.data or 'response' in request.data
                try:
                    await decide(
                        agent, request.user, thread_id=thread_id, call_id=call_id,
                        approve=True,
                        new_cap=parse_cap(value) if has_value else SUGGESTED,
                    )
                except SpendCapRefused as exc:
                    await _unclaim()
                    return Response({'error': str(exc)}, status=400)
            elif resolution == 'approved':
                try:
                    await approve_tool_call(
                        thread_id, call_id,
                        scope=str(request.data.get('scope') or 'once'),
                        # An agent run's thread id *is* its session id. Passed
                        # explicitly rather than relied on, as in `agent_approve`.
                        session_key=thread_id,
                        user_id=request.user.id,
                        # Narrowed approvals ("applies to this vendor"). Refused
                        # before anything is approved, so the row stays pending.
                        match=request.data.get('match') or None,
                        # An edit of the paused call (B3), approved once.
                        arguments=request.data.get('edited_arguments'),
                    )
                except ApprovalRefused as exc:
                    await _unclaim()
                    return Response({'error': str(exc)}, status=400)
            elif resolution == 'rejected':
                resumable = await reject_tool_call(
                    thread_id, call_id,
                    reason=str(message or value or ''),
                    user_id=request.user.id,
                )
            elif hitl_request.request_type == 'clarification' and action == 'skip':
                # Skipping an `ask_user` question: the run carries on with the
                # assumption it stated, exactly as a skip on the chat card does.
                resumable = await reject_tool_call(
                    thread_id, call_id, reason='skipped', user_id=request.user.id)
            elif hitl_request.request_type == 'clarification':
                # An `ask_user` question: the answer goes into the checkpoint,
                # checked against the question the run asked, and the run resumes
                # with it as the tool's result.
                from chat.turn.agent import NO_PAUSED_QUESTION, answer_question

                recorded, problem = await answer_question(thread_id, call_id, value)
                if not recorded and problem == NO_PAUSED_QUESTION:
                    # Nothing is paused on it (a row from before questions paused
                    # a run): close it as answered, with nothing to resume.
                    resumable = False
                elif not recorded:
                    await _unclaim()
                    return Response({'error': problem}, status=400)
            else:
                # Any other answer is not a tool decision; there is nothing to
                # write into the checkpoint for it.
                resumable = False

    except Exception:  # noqa: BLE001
        # The checkpoint write failed outright: give the row back so the
        # person can answer again, instead of leaving it claimed on a
        # decision that never reached the run. (R1)
        await _unclaim()
        logger.exception("[HITL] Checkpoint write failed for request %s", request_id)
        return Response({'error': 'Could not record that answer; please try again.'}, status=500)

    hitl_request.status = resolution
    hitl_request.response = {
        'action': action,
        'value': value,
        'message': message,
    }
    hitl_request.responded_at = timezone.now()
    await hitl_request.asave(
        update_fields=['status', 'response', 'responded_at', 'updated_at']
    )

    execution_id = None
    resume_error = ''
    if resumable:
        from agents.agent.runtime import resume_agent_run

        try:
            execution_id = await resume_agent_run(
                agent, user=request.user, thread_id=thread_id
            )
        except Exception as exc:  # noqa: BLE001
            # The answer is recorded either way. Failing the request here would
            # tell the user their decision did not land when it did, and they
            # have no second copy of it to send. But say the resume failed
            # (R1/R9): `resumed: false` + `resume_error`, so the Inbox does
            # not toast "Response sent" over a run that never resumed.
            logger.exception('[HITL] Could not resume run for request %s', request_id)
            resume_error = str(exc)

    return Response({
        'request_id': request_id,
        'status': hitl_request.status,
        'responded_at': hitl_request.responded_at,
        'execution_id': execution_id,
        'resumed': execution_id is not None,
        **({'resume_error': resume_error} if resume_error else {}),
    })
