import { describe, expect, it } from 'vitest';

import {
  CANONICAL_ORIGIN,
  SITE_DESCRIPTION,
  SITE_TAGLINE,
  canonicalUrl,
  headForPath,
  normalisePathname,
} from '../seo';

describe('headForPath', () => {
  it('gives the landing page the site title and description', () => {
    const head = headForPath('/');
    expect(head.title).toBe(`AIAAS — ${SITE_TAGLINE}`);
    expect(head.description).toBe(SITE_DESCRIPTION);
    expect(head.noindex).toBe(false);
  });

  it('keeps public pages indexable', () => {
    expect(headForPath('/privacy').noindex).toBe(false);
    expect(headForPath('/terms').noindex).toBe(false);
    expect(headForPath('/a/some-agent').noindex).toBe(false);
    expect(headForPath('/p/some-page').noindex).toBe(false);
  });

  it('keeps sign-in pages out of search results', () => {
    for (const path of ['/login', '/signup', '/forgot-password', '/oauth/callback']) {
      expect(headForPath(path).noindex, path).toBe(true);
    }
  });

  it('keeps the guest chat out of search, and the landing page in', () => {
    expect(headForPath('/').noindex).toBe(false);
    expect(headForPath('/chat').noindex).toBe(true);
    expect(headForPath('/chat/').noindex).toBe(true);
  });

  it('keeps the signed-in app out of search results', () => {
    for (const path of ['/ai-chat', '/agents', '/agents/42', '/agents/42/history', '/settings', '/runs', '/templates/x']) {
      expect(headForPath(path).noindex, path).toBe(true);
    }
  });

  it('treats an unknown path as a page not found, kept out of search', () => {
    const head = headForPath('/no-such-page');
    expect(head.title).toBe('Page not found — AIAAS');
    expect(head.noindex).toBe(true);
  });

  it('ignores a trailing slash', () => {
    expect(headForPath('/privacy/')).toEqual(headForPath('/privacy'));
    expect(headForPath('/')).toEqual(headForPath(''));
  });

  it('gives every named page the "— AIAAS" suffix the recent list strips', () => {
    // lib/recentPages.ts::pageTitle removes exactly this suffix to name a page.
    const suffix = /\s+[—–-]\s*AIAAS$/u;
    for (const path of ['/privacy', '/login', '/ai-chat', '/agents/new', '/runs', '/a/x']) {
      expect(headForPath(path).title, path).toMatch(suffix);
    }
  });
});

describe('canonicalUrl', () => {
  it('is the public origin plus the path, without query or hash', () => {
    expect(canonicalUrl('/privacy')).toBe(`${CANONICAL_ORIGIN}/privacy`);
    expect(canonicalUrl('/privacy/')).toBe(`${CANONICAL_ORIGIN}/privacy`);
    expect(canonicalUrl('/')).toBe(`${CANONICAL_ORIGIN}/`);
  });

  it('defaults to the production site', () => {
    // Only holds when the test run sets no VITE_PUBLIC_SITE_URL.
    if (!import.meta.env.VITE_PUBLIC_SITE_URL) {
      expect(CANONICAL_ORIGIN).toBe('https://aiaas.kaushaljain.com');
    }
  });
});

describe('normalisePathname', () => {
  it('strips trailing slashes and keeps the root', () => {
    expect(normalisePathname('/a/x/')).toBe('/a/x');
    expect(normalisePathname('///')).toBe('/');
    expect(normalisePathname('/')).toBe('/');
  });
});
