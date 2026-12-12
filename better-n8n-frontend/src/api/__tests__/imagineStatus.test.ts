import { describe, expect, it } from 'vitest';
import { isInFlight } from '../imagine';

describe('isInFlight', () => {
  it('counts queued, running and still-rendering generations as in flight', () => {
    expect(isInFlight('pending')).toBe(true);
    expect(isInFlight('processing')).toBe(true);
    expect(isInFlight('rendering')).toBe(true);
  });

  it('does not count finished or failed generations', () => {
    expect(isInFlight('completed')).toBe(false);
    expect(isInFlight('failed')).toBe(false);
  });

  it('treats a missing status as not in flight', () => {
    expect(isInFlight(undefined)).toBe(false);
    expect(isInFlight(null)).toBe(false);
  });
});
