/**
 * A server 400 as one message per field.
 *
 * DRF answers a rejected save as `{ field: ["message", ...] }`, and sometimes
 * a bare string. A form shows the first message beside the field it names;
 * a list of every message is not a sentence anyone can act on. Keys with no
 * usable message are dropped, so a non-field error never lands on a field.
 */
export function fieldMessages(data: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!data || typeof data !== 'object' || Array.isArray(data)) return out;
  for (const [field, value] of Object.entries(data as Record<string, unknown>)) {
    const message = Array.isArray(value)
      ? value.find((item): item is string => typeof item === 'string' && item.trim() !== '')
      : value;
    if (typeof message === 'string' && message.trim() !== '') out[field] = message;
  }
  return out;
}
