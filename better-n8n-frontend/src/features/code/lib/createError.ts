import { apiErrorMessage } from '@/lib/apiError';

export interface CreateError {
  message: string;
  detail?: string;
  /** The server says a GitHub token is the way out, so link to Connections. */
  needsToken: boolean;
}

const FALLBACK = 'The repository could not be added. Try again.';

export function toCreateError(err: unknown): CreateError {
  const data = (err as { response?: { data?: unknown } } | null)?.response?.data;
  // A proxy's HTML error page arrives as a string; it is not a message to show.
  const message = typeof data === 'string' ? FALLBACK : apiErrorMessage(err, FALLBACK);
  const { error, detail } = (data ?? {}) as { error?: unknown; detail?: unknown };
  return {
    message,
    // DRF's throttle reply has only `detail`, which is then already the message.
    detail: typeof error === 'string' && typeof detail === 'string' && detail ? detail : undefined,
    needsToken: /github token/i.test(message),
  };
}
