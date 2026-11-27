/**
 * nginx.conf and App.tsx must agree on which paths are app pages.
 *
 * nginx answers an unknown path with a real 404 (the app shell as its body)
 * and a known route with 200. The list of known routes lives in two places:
 * the `<Route path>` lines in App.tsx and the SPA `location ~` regexes in
 * nginx.conf. This test reads both as text and fails when a route has no
 * nginx entry, so a new page cannot quietly become a soft 404.
 */
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const here = dirname(fileURLToPath(import.meta.url));
// src/lib/__tests__ -> the frontend root
const frontendRoot = resolve(here, '../../..');
const app = readFileSync(resolve(frontendRoot, 'src/App.tsx'), 'utf8');
const nginx = readFileSync(resolve(frontendRoot, 'nginx.conf'), 'utf8');

/** The first path segment of every `<Route path="...">` in App.tsx. */
function routeSegments(source: string): string[] {
  const segments = new Set<string>();
  for (const match of source.matchAll(/<Route\s+path="([^"]+)"/g)) {
    const segment = match[1].replace(/^\//, '').split('/')[0];
    // "/" is the landing page and "*" is the catch-all; nginx handles both.
    if (segment && !segment.startsWith(':') && segment !== '*') segments.add(segment);
  }
  return [...segments].sort();
}

/**
 * The alternatives of every SPA location in nginx.conf, one per route segment.
 * The form is pinned: `location ~ ^/(?:a|b|c)(?:/|$) {`.
 */
function nginxSpaAlternatives(conf: string): string[] {
  const alternatives: string[] = [];
  for (const match of conf.matchAll(/^\s*location ~ \^\/\(\?:([^)]*)\)\(\?:\/\|\$\) \{/gm)) {
    alternatives.push(...match[1].split('|'));
  }
  return alternatives;
}

const alternatives = nginxSpaAlternatives(nginx);
const spaRegex = new RegExp(`^/(?:${alternatives.join('|')})(?:/|$)`);
const segments = routeSegments(app);

describe('nginx SPA routes match App.tsx', () => {
  it('reads the route list from App.tsx', () => {
    // A sanity check on the parser itself: if these go missing, the test
    // below would pass vacuously.
    expect(segments).toContain('ai-chat');
    expect(segments).toContain('login');
    expect(segments).toContain('a');
    expect(segments.length).toBeGreaterThan(30);
  });

  it('finds the SPA location blocks in nginx.conf', () => {
    expect(alternatives).toContain('login');
    expect(alternatives).toContain('privacy');
    expect(alternatives).toContain('a');
    expect(alternatives).toContain('p');
  });

  it.each(segments)('serves the app route /%s from nginx', (segment) => {
    expect(spaRegex.test(`/${segment}`)).toBe(true);
    expect(spaRegex.test(`/${segment}/`)).toBe(true);
  });

  it('answers an unknown path with a 404, not the app shell', () => {
    expect(spaRegex.test('/definitely-not-a-page')).toBe(false);
    expect(spaRegex.test('/wp-login.php')).toBe(false);
  });

  it('keeps link-preview bots out of Googlebot', () => {
    // Googlebot renders JavaScript and must see the real page. The map line
    // (not the comment above it, which names Googlebot on purpose) is checked.
    const mapLine = nginx.split(/\r?\n/).find((line) => line.includes('~*('));
    expect(mapLine).toBeDefined();
    expect(mapLine).toMatch(/facebookexternalhit/);
    expect(mapLine?.toLowerCase()).not.toContain('googlebot');
  });
});
