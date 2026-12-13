import type { SseEvent } from '@/api/sse';

type Send = (onEvent: (event: SseEvent) => void, signal: AbortSignal) => Promise<void>;

/**
 * Keeps a pause card up until the server has taken the answer to it.
 *
 * Approve, deny and answer used to clear the card before sending, so a send
 * that failed (an expired token, a dropped connection, a 5xx) lost the card
 * and whatever had been typed into a question. The server starts speaking
 * only once it has accepted the answer, so its first frame is the signal.
 * `onAccepted` runs on that frame, at most once, and before the frame is
 * folded into the view, so a new pause that arrives in the same stream still
 * wins over the clear.
 */
export function clearOnAccepted(send: Send, onAccepted: () => void): Send {
  return (onEvent, signal) => {
    let accepted = false;
    return send((event) => {
      if (!accepted) {
        accepted = true;
        onAccepted();
      }
      onEvent(event);
    }, signal);
  };
}
