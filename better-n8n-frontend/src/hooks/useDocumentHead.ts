/**
 * The one writer of the page's search and share tags: `<title>`, description,
 * canonical link, Open Graph URL/title/description and the robots meta.
 *
 * The route table lives in `lib/seo.ts`. This module applies it.
 *
 * Two rules keep it from fighting the rest of the app:
 *
 * - The title is written when the pathname changes, not on every render. The
 *   chat's progress marker (`features/chat/hooks/useTitleProgress.ts`) writes
 *   `document.title` while a turn runs, and it must not be overwritten by this
 *   hook on each render.
 * - A page that knows its own name after it loads (a shared agent, a published
 *   page) calls `setDocumentHead`. The override is kept against its path, so
 *   it survives the route effect running after it and never leaks to another
 *   page.
 */
import { useEffect } from 'react';

import { canonicalUrl, headForPath, titled, type RouteHead } from '@/lib/seo';

interface Override {
  path: string;
  title: string;
  description: string;
  noindex: boolean;
}

let override: Override | null = null;

function ensureMeta(attr: 'name' | 'property', key: string): HTMLMetaElement {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement('meta');
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  return el;
}

function ensureCanonical(): HTMLLinkElement {
  let el = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!el) {
    el = document.createElement('link');
    el.rel = 'canonical';
    document.head.appendChild(el);
  }
  return el;
}

function applyHead(pathname: string, head: RouteHead): void {
  const url = canonicalUrl(pathname);
  document.title = head.title;
  ensureMeta('name', 'description').content = head.description;
  ensureCanonical().href = url;
  ensureMeta('property', 'og:title').content = head.title;
  ensureMeta('property', 'og:description').content = head.description;
  ensureMeta('property', 'og:url').content = url;

  const robots = document.head.querySelector('meta[name="robots"]');
  if (head.noindex) {
    ensureMeta('name', 'robots').content = 'noindex';
  } else if (robots) {
    robots.remove();
  }
}

function currentPathname(): string {
  return window.location.pathname;
}

/**
 * Names the page on the current path, for a page that learns its own title
 * after it has loaded. Call it from an effect once the data is in. `noindex`
 * defaults to the route table's answer; a private page passes true.
 */
export function setDocumentHead(head: { name: string; description: string; noindex?: boolean }): void {
  const path = currentPathname();
  const base = headForPath(path);
  override = {
    path,
    title: titled(head.name),
    description: head.description || base.description,
    noindex: head.noindex ?? base.noindex,
  };
  applyHead(path, { ...base, ...override });
}

/** Applies the head for `pathname`. Exported for tests of the override rule. */
export function applyRouteHead(pathname: string): void {
  const base = headForPath(pathname);
  if (override && override.path === pathname) {
    applyHead(pathname, { ...base, ...override });
    return;
  }
  applyHead(pathname, base);
}

/** Keeps the head in step with the route. Mount once, inside the router. */
export function useDocumentHead(pathname: string): void {
  useEffect(() => {
    applyRouteHead(pathname);
  }, [pathname]);
}
