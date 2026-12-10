/**
 * Shared plumbing for the filmed flows: the seeded account (`e2e/seed.py`),
 * API sign-in that puts tokens where the app reads them, and the chat
 * composer moves every chat flow repeats.
 *
 * The backend is the scripted-model e2e server on port 8765
 * (`manage.py e2e_serve`); `E2E_API_URL` overrides where Node-side API calls
 * go. Browser calls go through the vite proxy (`E2E_API_TARGET`), so the
 * page itself never knows the difference.
 */
import { expect, request, type APIRequestContext, type Page } from '@playwright/test';

export const API = process.env.E2E_API_URL ?? 'http://localhost:8765';

/** The seeded flow account (`Backend/e2e/seed.py`). Public on purpose. */
export const SEEDED = {
  email: 'flow@e2e.test',
  password: 'Flow-e2e-2026!',
};

export interface SeededAccount {
  access: string;
  refresh: string;
  userId: number;
}

/** Log in as the seeded account over the API and return its tokens. */
export async function seededAccount(): Promise<SeededAccount> {
  const ctx = await request.newContext({ baseURL: API });
  try {
    const r = await ctx.post(`${API}/api/auth/login/`, {
      data: { email: SEEDED.email, password: SEEDED.password },
    });
    expect(r.ok(), `seeded login should succeed (HTTP ${r.status()})`).toBeTruthy();
    const body = (await r.json()) as {
      access: string;
      refresh: string;
      user?: { id: number };
    };
    return { access: body.access, refresh: body.refresh, userId: body.user?.id ?? 0 };
  } finally {
    await ctx.dispose();
  }
}

/** An API client signed in as the seeded account. Caller disposes. */
export async function seededApi(): Promise<APIRequestContext> {
  const { access } = await seededAccount();
  return request.newContext({
    extraHTTPHeaders: { Authorization: `Bearer ${access}` },
    timeout: 120_000,
  });
}

/**
 * Sign the page in as the seeded account before its first script runs (the
 * tokens live in localStorage; see tests/e2e/helpers/session.ts). Reads
 * seeded, fresh each call — tokens are short-lived JWTs.
 */
export async function signInSeeded(page: Page): Promise<SeededAccount> {
  const account = await seededAccount();
  await page.addInitScript(
    ({ access, refresh }) => {
      localStorage.setItem('access_token', access);
      localStorage.setItem('refresh_token', refresh);
    },
    { access: account.access, refresh: account.refresh },
  );
  return account;
}

/** The chat composer. Its placeholder in normal mode is the tell. */
export function composer(page: Page) {
  return page.getByPlaceholder('Ask anything...');
}

/** Type a message and send it with Enter (Shift+Enter is the newline). */
export async function sendChat(page: Page, text: string): Promise<void> {
  const box = composer(page);
  await box.click();
  await box.fill(text);
  await box.press('Enter');
}

/** The seeded agent called `name` (Researcher, Messenger, …). */
export async function agentIdByName(api: APIRequestContext, name: string): Promise<number> {
  const r = await api.get(`${API}/api/orchestrator/agents/`);
  const body = (await r.json()) as
    | { results?: { id: number; name: string }[] }
    | { id: number; name: string }[];
  const agents = Array.isArray(body) ? body : body.results ?? [];
  const hit = agents.find((a) => a.name === name);
  if (!hit) throw new Error(`seeded agent ${name} not found`);
  return hit.id;
}

/** Start an agent run over the API; returns its execution id. */
export async function startRunByName(
  api: APIRequestContext,
  name: string,
  goal: string,
): Promise<string> {
  const id = await agentIdByName(api, name);
  const r = await api.post(`${API}/api/orchestrator/agents/${id}/execute/`, { data: { goal } });
  expect(r.status(), `starting ${name}`).toBe(202);
  return ((await r.json()) as { execution_id: string }).execution_id;
}

/** Start a Weekly reporter run and wait until it pauses for approval. */
export async function arrangePausedWeeklyRun(api: APIRequestContext): Promise<string> {
  const executionId = await startRunByName(api, 'Weekly reporter', "Write this week's summary.");
  await pollApi(api, `/api/logs/executions/${executionId}/`,
    (b: { status: string }) => b.status === 'paused');
  return executionId;
}

/** The text of notes/<name> under the seeded account, or '' while absent. */
export async function fileTextByName(api: APIRequestContext, name: string): Promise<string> {
  const found = await api.get(`${API}/api/inference/documents/search/`, { params: { q: name } });
  if (!found.ok()) return '';
  const body = (await found.json()) as { exact: { id: number }[]; fuzzy: { id: number }[] };
  const hit = [...body.exact, ...body.fuzzy][0];
  if (!hit) return '';
  const download = await api.get(`${API}/api/inference/documents/${hit.id}/download/`);
  return download.ok() ? await download.text() : '';
}

/**
 * Select the approval row this test just arranged, in Activity's queue.
 *
 * The seed's own paused request is still queued (and expires after a few
 * minutes), so "the first pending row" is not reliably ours. Ours is the
 * newest non-expired Weekly reporter row; clicking it selects it in the
 * detail pane. Harmless when it is the only row (already selected).
 */
export async function selectFreshApprovalRow(page: Page): Promise<void> {
  // Prefer the row stamped "just now" (the run this test arranged seconds
  // ago); the queue lists newest first, so that is the first match. Fall
  // back to the first non-expired Weekly reporter row.
  const justNow = page
    .locator('button')
    .filter({ hasText: 'Weekly reporter' })
    .filter({ hasText: 'just now' })
    .first();
  if ((await justNow.count()) > 0) {
    await justNow.click({ timeout: 10_000 }).catch(() => {});
    return;
  }
  const row = page
    .locator('button')
    .filter({ hasText: 'Weekly reporter' })
    .filter({ hasNotText: 'expired' })
    .first();
  await row.click({ timeout: 10_000 }).catch(() => {});
}

/** Poll an API path until a predicate over its JSON holds (deterministic
 *  readiness for state the UI will then assert on — never a fixed sleep). */
export async function pollApi<T>(
  api: APIRequestContext,
  path: string,
  pick: (body: T) => boolean,
  { timeoutMs = 90_000, intervalMs = 1_000 }: { timeoutMs?: number; intervalMs?: number } = {},
): Promise<T> {
  const deadline = Date.now() + timeoutMs;
  let lastStatus = 0;
  let lastBody: T | null = null;
  while (Date.now() < deadline) {
    const r = await api.get(`${API}${path}`);
    lastStatus = r.status();
    if (r.ok()) {
      lastBody = (await r.json()) as T;
      if (pick(lastBody)) return lastBody;
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
  throw new Error(
    `Timed out waiting for ${path} (last HTTP ${lastStatus}): ${JSON.stringify(lastBody)?.slice(0, 400)}`,
  );
}
