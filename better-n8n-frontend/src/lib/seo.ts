/**
 * Search and share metadata, per route.
 *
 * Pure: a table from a pathname to the title, the description and whether the
 * page should be kept out of search results. Nothing here touches the DOM.
 * `hooks/useDocumentHead.ts` is the one writer of these tags, and
 * `index.html` carries the same site-wide values for the first paint and for
 * crawlers that do not run JavaScript.
 *
 * Titles keep the "— AIAAS" suffix. `lib/recentPages.ts::pageTitle` strips
 * exactly that suffix to name a page in the recent list, so do not change the
 * separator without changing it there too.
 */
import { parseOrigin } from './origins';

export const SITE_NAME = 'AIAAS';
export const SITE_TAGLINE = 'AI agents that plan, delegate and get work done';
export const SITE_DESCRIPTION =
  'AIAAS is a chat assistant that plans and delegates work to configurable AI agents, with your files, knowledge bases, connectors, schedules and evals.';

/**
 * The public address canonical links and share previews point at. It is not
 * `window.location.origin`: a canonical link must name the site people find,
 * whichever host served this copy of the page.
 */
export const CANONICAL_ORIGIN: string =
  parseOrigin(import.meta.env.VITE_PUBLIC_SITE_URL) ?? 'https://aiaas.kaushaljain.com';

export interface RouteHead {
  title: string;
  description: string;
  /** True keeps the page out of search results (`<meta name="robots" content="noindex">`). */
  noindex: boolean;
}

/** "<page> — AIAAS", the form every title takes. */
export function titled(page: string): string {
  return `${page} — ${SITE_NAME}`;
}

const HOME: RouteHead = {
  title: `${SITE_NAME} — ${SITE_TAGLINE}`,
  description: SITE_DESCRIPTION,
  noindex: false,
};

/** Public pages, indexable. */
const PUBLIC: Record<string, RouteHead> = {
  '/': HOME,
  '/privacy': {
    title: titled('Privacy'),
    description: 'How AIAAS handles your account, your files and your data.',
    noindex: false,
  },
  '/terms': {
    title: titled('Terms'),
    description: 'The terms for using AIAAS.',
    noindex: false,
  },
};

/** Sign-in and account pages: useful to the people who use them, not to search. */
const ACCOUNT: Record<string, RouteHead> = {
  '/login': { title: titled('Log in'), description: SITE_DESCRIPTION, noindex: true },
  '/signup': { title: titled('Sign up'), description: SITE_DESCRIPTION, noindex: true },
  '/forgot-password': { title: titled('Reset password'), description: SITE_DESCRIPTION, noindex: true },
  '/auth/google/callback': { title: titled('Signing in'), description: SITE_DESCRIPTION, noindex: true },
  '/oauth/callback': { title: titled('Connecting an account'), description: SITE_DESCRIPTION, noindex: true },
};

/**
 * The guest chat. It is an app surface, not a page to rank: a bare chat with
 * no context answers no question a stranger arrives with. Search should find
 * the landing page at `/`, so this one is kept out of the index.
 */
const GUEST: Record<string, RouteHead> = {
  '/chat': { title: titled('Try the chat'), description: SITE_DESCRIPTION, noindex: true },
};

/** The signed-in app. Every one of these is behind a login. */
function app(page: string): RouteHead {
  return { title: titled(page), description: SITE_DESCRIPTION, noindex: true };
}

const APP: Record<string, RouteHead> = {
  '/ai-chat': app('Chat'),
  '/documents': app('Files'),
  '/pages': app('Pages'),
  '/dashboards': app('Dashboards'),
  '/apps': app('Apps'),
  '/connections': app('Connections'),
  '/credentials': app('Credentials'),
  '/settings': app('Settings'),
  '/runs': app('Activity'),
  '/schedules': app('Schedules'),
  '/agents': app('Agents'),
  '/agents/new': app('New agent'),
  '/templates': app('Templates'),
  '/skills': app('Skills'),
  '/team': app('Team knowledge'),
  '/solutions': app('Team knowledge'),
  '/evals': app('Evals'),
  '/imagine': app('Imagine'),
  '/profile': app('Profile'),
  '/tools': app('Tools'),
  '/code': app('Code'),
};

/** Parameterised routes, tried in order after the exact table. */
const PATTERNS: Array<[RegExp, RouteHead]> = [
  // A shared agent and a published page are public by their own visibility.
  // Their real names replace these defaults once the page has loaded.
  [/^\/a\/[^/]+$/, { title: titled('Shared agent'), description: 'An AI agent shared on AIAAS.', noindex: false }],
  [/^\/p\/[^/]+$/, { title: titled('Shared page'), description: 'A page shared on AIAAS.', noindex: false }],
  [/^\/agents\/[^/]+$/, app('Agent')],
  [/^\/agents\/[^/]+\/history$/, app('Agent history')],
  [/^\/templates\/[^/]+$/, app('Template')],
  [/^\/apps\/[^/]+$/, app('App')],
];

/** A pathname without its trailing slash, except the root. */
export function normalisePathname(pathname: string): string {
  const trimmed = pathname.replace(/\/+$/, '');
  return trimmed === '' ? '/' : trimmed;
}

/**
 * The canonical URL for a pathname: the public origin plus the path, never the
 * query string or the hash, so `?tab=x` and `#y` do not create duplicates.
 */
export function canonicalUrl(pathname: string): string {
  return `${CANONICAL_ORIGIN}${normalisePathname(pathname)}`;
}

/**
 * The head for a route. Anything the app does not know is a 404 page inside
 * the app, so it is kept out of search results.
 */
export function headForPath(pathname: string): RouteHead {
  const path = normalisePathname(pathname);
  const exact = PUBLIC[path] ?? ACCOUNT[path] ?? GUEST[path] ?? APP[path];
  if (exact) return exact;
  for (const [pattern, head] of PATTERNS) {
    if (pattern.test(path)) return head;
  }
  return { title: titled('Page not found'), description: SITE_DESCRIPTION, noindex: true };
}
