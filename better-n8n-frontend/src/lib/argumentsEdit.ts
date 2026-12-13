/**
 * Editing a tool request's arguments before approving it (B3).
 *
 * Pure: the chat approval card and the Inbox both draw an editor from this,
 * so the two cannot disagree about what a field is or how it parses back.
 *
 * The server is the judge (`Backend/chat/turn/edits.py`): same tool, only
 * arguments it takes, same kinds of value, approved once, and the dispatch
 * doors still check the edited call against the agent's grants and scopes.
 * This module only keeps a person from sending something that would be
 * refused for a typo: a number that is not a number, a list that is not JSON.
 */

/** How one argument is edited. */
export type FieldKind = 'text' | 'longtext' | 'number' | 'boolean' | 'json';

export interface ArgumentField {
  key: string;
  kind: FieldKind;
  /** What the input shows: text for every kind but `boolean`. */
  value: string | boolean;
}

/** Text over this length, or with a line break, gets a multi-line box. */
const LONG_TEXT = 80;

/** Argument names that are a message body, whatever their length. */
const BODY_KEYS = /^(body|text|content|message|description|html|markdown|notes?)$/i;

function kindOf(key: string, value: unknown): FieldKind {
  if (typeof value === 'boolean') return 'boolean';
  if (typeof value === 'number') return 'number';
  if (typeof value === 'string') {
    return value.length > LONG_TEXT || value.includes('\n') || BODY_KEYS.test(key)
      ? 'longtext'
      : 'text';
  }
  return 'json';
}

/** The fields an editor draws, in the call's own argument order. */
export function toFields(args: Record<string, unknown>): ArgumentField[] {
  return Object.entries(args).map(([key, value]) => {
    const kind = kindOf(key, value);
    if (kind === 'boolean') return { key, kind, value: Boolean(value) };
    if (kind === 'json') return { key, kind, value: JSON.stringify(value, null, 2) };
    return { key, kind, value: String(value) };
  });
}

export type ParseResult =
  | { ok: true; args: Record<string, unknown> }
  | { ok: false; errors: Record<string, string> };

/** The fields back into arguments, or the fields that do not parse. */
export function fromFields(fields: ArgumentField[]): ParseResult {
  const args: Record<string, unknown> = {};
  const errors: Record<string, string> = {};
  for (const field of fields) {
    if (field.kind === 'boolean') {
      args[field.key] = Boolean(field.value);
    } else if (field.kind === 'number') {
      const text = String(field.value).trim();
      const number = Number(text);
      if (text === '' || !Number.isFinite(number)) errors[field.key] = 'Enter a number.';
      else args[field.key] = number;
    } else if (field.kind === 'json') {
      try {
        args[field.key] = JSON.parse(String(field.value));
      } catch {
        errors[field.key] = 'This is not valid JSON.';
      }
    } else {
      args[field.key] = String(field.value);
    }
  }
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, args };
}

/** The argument names whose value differs between the two calls. */
export function changedKeys(
  original: Record<string, unknown>,
  edited: Record<string, unknown>,
): string[] {
  const keys = Array.from(new Set([...Object.keys(original), ...Object.keys(edited)]));
  return keys.filter((key) => JSON.stringify(original[key]) !== JSON.stringify(edited[key]));
}

/** One field with a new value; the rest untouched. */
export function setField(
  fields: ArgumentField[],
  key: string,
  value: string | boolean,
): ArgumentField[] {
  return fields.map((field) => (field.key === key ? { ...field, value } : field));
}
