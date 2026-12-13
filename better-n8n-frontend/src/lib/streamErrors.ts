/**
 * What the chat says when the request itself fails — before or while the
 * server streams a turn — as opposed to a model failing, which the backend
 * already explains (`llm/access.py::explain_provider_failure`).
 *
 * These were shown as-is: "Stream request failed: 502" during every deploy,
 * "Failed to fetch" when the network dropped, a proxy's HTML page. Each case
 * says what happened and what to do. A sentence the server wrote on purpose
 * (the input sanitizer, the content policy, a missing credential) is kept.
 */

const GENERIC = /^Stream request failed: \d+$/;

function serverSentence(message: string): boolean {
  const m = message.trim();
  return m !== '' && !GENERIC.test(m) && !m.startsWith('<') && !m.startsWith('{');
}

/**
 * What a guest hits instead of a rate-limit sentence. The free endpoint's
 * throttle (`Backend/chat/guest/views.py::_check_guest_throttles`) answers
 * "Rate limit exceeded. Try again in Ns, or log in for higher limits." —
 * shown verbatim that reads as an error, when it is really the upsell: log
 * in for a higher limit, upgrade for more. So a guest 429 is replaced with
 * this before the server-sentence passthrough below can return it as-is.
 */
export const GUEST_RATE_LIMIT_MESSAGE =
  "You've reached the free guest limit. Log in to keep going — a free account raises your limits, and an upgrade raises them further.";

/** The guest throttle's own wording (and the demo provider's 429 twin). */
const GUEST_RATE_LIMIT = /rate limit exceeded|log in for higher limits|demo is rate-limited/i;

/** True for a message that is the free/guest endpoint's rate limit. */
export function isGuestRateLimitError(message: unknown): boolean {
  return typeof message === 'string' && GUEST_RATE_LIMIT.test(message);
}

export interface StreamFailureContext {
  /** The turn ran on the unauthenticated guest endpoint. */
  guest?: boolean;
}

export function describeStreamFailure(
  status: number | undefined,
  message: string | undefined,
  ctx: StreamFailureContext = {},
): string {
  const text = (message ?? '').trim();
  const lower = text.toLowerCase();

  if (status === undefined || status === 0) {
    if (lower.includes('failed to fetch') || lower.includes('networkerror')
        || lower.includes('network error') || lower.includes('load failed')
        || lower.includes('input stream') || lower.includes('network')) {
      return typeof navigator !== 'undefined' && navigator.onLine === false
        ? 'You appear to be offline. Reconnect and send your message again.'
        : 'The connection to the server dropped. If the answer was already on its way it may still finish — reopen the chat in a moment. Otherwise, send your message again.';
    }
    return text || 'Something went wrong while sending. Send your message again.';
  }

  // Before the passthrough: the guest throttle's sentence is deliberately
  // worded, but a guest should hear "log in / upgrade", not the throttle.
  if ((ctx.guest && status === 429) || (status === 429 && isGuestRateLimitError(text))) {
    return GUEST_RATE_LIMIT_MESSAGE;
  }

  if (serverSentence(text)) return text;

  if (status === 401) return 'Your sign-in has expired. Sign in again, then send your message.';
  if (status === 403) return 'You do not have access to this conversation.';
  if (status === 404) return 'This conversation no longer exists. Start a new chat.';
  if (status === 413) return 'That message or attachment is too large to send. Shorten it or attach a smaller file.';
  if (status === 429) return 'You are sending messages faster than allowed. Wait a moment, then send again.';
  if (status === 502 || status === 503 || status === 504) {
    return 'The server is restarting or busy right now, so your message was not sent. Wait a few seconds and send it again.';
  }
  if (status >= 500) return 'The server hit an error before answering, so your message was not sent. Send it again; if it keeps happening, start a new chat.';
  return `The request was refused (HTTP ${status}). Send your message again.`;
}
