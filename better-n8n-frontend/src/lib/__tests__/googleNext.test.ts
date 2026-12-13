// @vitest-environment jsdom
/**
 * The landing path survives the Google round trip.
 *
 * Google sends the browser away and back with only `code` and `state`, so the
 * `?next=` a visitor arrived with has to be kept in sessionStorage. These tests
 * walk the whole path: the protected-route redirect, the login screen reading
 * it, the stash before Google, and the callback reading it back.
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { DEFAULT_LANDING, nextFrom, withNext } from '../nextPath';
import { rememberGoogleNext, takeGoogleNext } from '../googleAuth';

describe('the landing path through a Google sign-in', () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it('survives the protected-route redirect, the stash and the callback', () => {
    // 1. ProtectedRoute sends a visitor on a deep link to the login screen.
    const deepLink = '/agents/42?tab=runs#latest';
    const loginUrl = withNext('/login', deepLink);

    // 2. The login screen reads it and stashes it before leaving for Google.
    rememberGoogleNext(nextFrom(loginUrl.slice(loginUrl.indexOf('?'))));

    // 3. Google comes back to /auth/google/callback with no `next` at all.
    // 4. The callback reads the stash back.
    expect(takeGoogleNext()).toBe(deepLink);
  });

  it('is read once, so a later sign-in does not inherit it', () => {
    rememberGoogleNext('/templates/x');
    expect(takeGoogleNext()).toBe('/templates/x');
    expect(takeGoogleNext()).toBe(DEFAULT_LANDING);
  });

  it('falls back to the default when nothing was stashed', () => {
    expect(takeGoogleNext()).toBe(DEFAULT_LANDING);
  });

  it('refuses a hostile value on the way in', () => {
    rememberGoogleNext('https://evil.example/steal');
    expect(takeGoogleNext()).toBe(DEFAULT_LANDING);
  });

  it('refuses a hostile value planted in storage, on the way out', () => {
    // Storage is same-origin, but the read is validated anyway: nothing that
    // reaches navigate() is an absolute URL or a protocol-relative one.
    sessionStorage.setItem('aiaas.googleNext', '//evil.example');
    expect(takeGoogleNext()).toBe(DEFAULT_LANDING);
    expect(sessionStorage.getItem('aiaas.googleNext')).toBeNull();
  });
});
