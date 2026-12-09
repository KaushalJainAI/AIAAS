import { describe, expect, it } from 'vitest';

import { changedKeys, fromFields, setField, toFields } from '../argumentsEdit';

const ARGS = {
  to: 'a@example.com',
  body: 'Hello',
  count: 2,
  urgent: false,
  cc: ['b@example.com'],
};

describe('toFields', () => {
  it('picks an input per kind of value, in the call order', () => {
    expect(toFields(ARGS).map((f) => [f.key, f.kind])).toEqual([
      ['to', 'text'],
      ['body', 'longtext'],
      ['count', 'number'],
      ['urgent', 'boolean'],
      ['cc', 'json'],
    ]);
  });

  it('gives long or multi-line text a multi-line box', () => {
    expect(toFields({ subject: 'x'.repeat(100) })[0].kind).toBe('longtext');
    expect(toFields({ subject: 'a\nb' })[0].kind).toBe('longtext');
  });
});

describe('fromFields', () => {
  it('round-trips an untouched call exactly', () => {
    expect(fromFields(toFields(ARGS))).toEqual({ ok: true, args: ARGS });
  });

  it('reads an edited value back as the same kind', () => {
    let fields = toFields(ARGS);
    fields = setField(fields, 'count', '5');
    fields = setField(fields, 'urgent', true);
    fields = setField(fields, 'cc', '["c@example.com"]');
    const result = fromFields(fields);
    expect(result.ok && result.args).toMatchObject({ count: 5, urgent: true, cc: ['c@example.com'] });
  });

  it('names the fields that do not parse instead of guessing', () => {
    let fields = toFields(ARGS);
    fields = setField(fields, 'count', 'two');
    fields = setField(fields, 'cc', '[oops');
    const result = fromFields(fields);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(Object.keys(result.errors).sort()).toEqual(['cc', 'count']);
  });

  it('refuses an empty number rather than sending zero', () => {
    const result = fromFields(setField(toFields({ count: 2 }), 'count', ' '));
    expect(result.ok).toBe(false);
  });
});

describe('changedKeys', () => {
  it('lists only what differs', () => {
    expect(changedKeys(ARGS, { ...ARGS, to: 'z@example.com' })).toEqual(['to']);
    expect(changedKeys(ARGS, { ...ARGS })).toEqual([]);
  });
});
