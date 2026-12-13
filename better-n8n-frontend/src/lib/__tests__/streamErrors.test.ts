import { describe, expect, it } from 'vitest';
import { describeStreamFailure, GUEST_RATE_LIMIT_MESSAGE, isGuestRateLimitError } from '../streamErrors';

describe('describeStreamFailure', () => {
  it('explains a restart instead of printing the status', () => {
    const text = describeStreamFailure(502, 'Stream request failed: 502');
    expect(text).toContain('restarting or busy');
    expect(text).not.toContain('Stream request failed');
  });

  it('never shows a proxy HTML page', () => {
    expect(describeStreamFailure(504, '<html><body>504 Gateway Time-out</body></html>')).toContain('restarting or busy');
  });

  it('keeps a sentence the server wrote on purpose', () => {
    const policy = 'That request is not something this platform can help with.';
    expect(describeStreamFailure(400, policy)).toBe(policy);
  });

  it('explains a dropped connection', () => {
    expect(describeStreamFailure(undefined, 'Failed to fetch')).toMatch(/offline|connection to the server dropped/);
  });

  it('names throttling, size and sign-in', () => {
    expect(describeStreamFailure(429, 'Stream request failed: 429')).toContain('faster than allowed');
    expect(describeStreamFailure(413, 'Stream request failed: 413')).toContain('too large');
    expect(describeStreamFailure(401, 'Stream request failed: 401')).toContain('sign-in has expired');
  });

  it('tells a guest to log in and upgrade instead of showing the throttle sentence', () => {
    // The exact sentence the guest endpoint's throttle sends.
    const backend = 'Rate limit exceeded. Try again in 42s, or log in for higher limits.';
    for (const text of [
      describeStreamFailure(429, backend, { guest: true }),
      describeStreamFailure(429, 'Stream request failed: 429', { guest: true }),
      // Even without the guest flag, that wording is unmistakably the free endpoint's.
      describeStreamFailure(429, backend),
    ]) {
      expect(text).toBe(GUEST_RATE_LIMIT_MESSAGE);
      expect(text).toContain('Log in');
      expect(text.toLowerCase()).toContain('upgrade');
      expect(text).not.toContain('Rate limit exceeded');
    }
  });

  it('keeps signed-in throttling as-is (only the guest wording is replaced)', () => {
    const sentence = 'Request was throttled. Expected available in 10 seconds.';
    const text = describeStreamFailure(429, sentence);
    expect(text).toBe(sentence);
    expect(text).not.toBe(GUEST_RATE_LIMIT_MESSAGE);
  });

  it('recognises the guest rate-limit sentences', () => {
    expect(isGuestRateLimitError('Rate limit exceeded. Try again in 42s, or log in for higher limits.')).toBe(true);
    expect(isGuestRateLimitError('Rate limit exceeded on the free models. Log in for higher limits.')).toBe(true);
    expect(isGuestRateLimitError('The demo is rate-limited right now. Try again shortly.')).toBe(true);
    expect(isGuestRateLimitError('Something else went wrong')).toBe(false);
    expect(isGuestRateLimitError(undefined)).toBe(false);
  });
});
