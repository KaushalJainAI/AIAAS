/**
 * The builder puts a server 400 beside the field it names. DRF sends
 * `{ field: [message] }`; this must keep the first message per field and drop
 * anything that would land on no field.
 */
import { describe, expect, it } from 'vitest';
import { fieldMessages } from '../fieldErrors';

describe('fieldMessages', () => {
  it('keeps the first message for each field a 400 names', () => {
    expect(
      fieldMessages({
        maxRunSeconds: ['Must be at most 3600.', 'Must be a whole number.'],
        name: ['This field may not be blank.'],
      }),
    ).toEqual({
      maxRunSeconds: 'Must be at most 3600.',
      name: 'This field may not be blank.',
    });
  });

  it('accepts a bare string as the message for a field', () => {
    expect(fieldMessages({ model: 'Unknown model.' })).toEqual({ model: 'Unknown model.' });
  });

  it('drops empty messages and non-object bodies', () => {
    expect(fieldMessages({ name: [], brief: ['   '] })).toEqual({});
    expect(fieldMessages('Bad request')).toEqual({});
    expect(fieldMessages(undefined)).toEqual({});
    expect(fieldMessages(['x'])).toEqual({});
  });
});
