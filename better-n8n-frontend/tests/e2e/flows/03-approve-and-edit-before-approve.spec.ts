/**
 * Flow 3: approve a tool call; edit a tool call before approving it (B3,
 * H-194).
 *
 * The Weekly reporter runs with autonomy "ask": its `write_file` pauses.
 * Each test arranges its own paused run over the API (the flows share one
 * seeded account, so no test consumes another's), then drives the Activity
 * "needs your attention" card — the plain Approve button in one, Edit →
 * change the file content → Approve in the other — and checks the file
 * that lands is the file that was approved.
 */
import { expect, test } from '@playwright/test';

import { API, pollApi, seededApi, selectFreshApprovalRow, signInSeeded } from './helpers/flows';

const EDIT_MARKER = 'Edited by the flow test before approving.';

/** Start a Weekly reporter run over the API and wait until it pauses. */
async function arrangePausedRun(): Promise<string> {
  const api = await seededApi();
  try {
    const list = await api.get(`${API}/api/orchestrator/agents/`);
    const body = (await list.json()) as
      | { results?: { id: number; name: string }[] }
      | { id: number; name: string }[];
    const agents = Array.isArray(body) ? body : body.results;
    const weekly = (Array.isArray(agents) ? agents : []).find((a) => a.name === 'Weekly reporter');
    if (!weekly) throw new Error('seeded Weekly reporter agent not found');
    const started = await api.post(`${API}/api/orchestrator/agents/${weekly.id}/execute/`, {
      data: { goal: "Write this week's summary." },
    });
    expect(started.status(), 'starting the Weekly reporter').toBe(202);
    const { execution_id } = (await started.json()) as { execution_id: string };
    await pollApi(api, `/api/logs/executions/${execution_id}/`,
      (b: { status: string }) => b.status === 'paused');
    return execution_id;
  } finally {
    await api.dispose();
  }
}

/** The text of notes/weekly-summary.md, or '' while it does not exist yet. */
async function summaryText(): Promise<string> {
  const api = await seededApi();
  try {
    const found = await api.get(`${API}/api/inference/documents/search/`, {
      params: { q: 'weekly-summary.md' },
    });
    if (!found.ok()) return '';
    const body = (await found.json()) as {
      exact: { id: number }[];
      fuzzy: { id: number }[];
    };
    const hit = [...body.exact, ...body.fuzzy][0];
    if (!hit) return '';
    const download = await api.get(`${API}/api/inference/documents/${hit.id}/download/`);
    return download.ok() ? await download.text() : '';
  } finally {
    await api.dispose();
  }
}

test.describe.configure({ mode: 'serial' });

test('approve a paused tool call from Activity', async ({ page }) => {
  await arrangePausedRun();
  await signInSeeded(page);

  await test.step('the request waits in Activity', async () => {
    await page.goto('/runs');
    await expect(page.getByText(/requests? needs? your attention/)).toBeVisible({ timeout: 20_000 });
    // The queue row and the detail heading both say "Save a file"; on a
    // phone one of them is in the hidden pane, so match the visible one.
    await expect(page.locator('p:visible', { hasText: 'Save a file' }).first())
      .toBeVisible({ timeout: 20_000 });
    await selectFreshApprovalRow(page);
  });

  await test.step('approve it as written', async () => {
    await page.getByRole('button', { name: 'Approve', exact: true }).last().click();
    await expect(page.getByText('Response sent')).toBeVisible({ timeout: 15_000 });
  });

  await test.step('the file lands as written, without the edit marker', async () => {
    await expect.poll(summaryText, { timeout: 60_000 }).toContain('Weekly summary');
    await expect.poll(summaryText, { timeout: 10_000 }).not.toContain(EDIT_MARKER);
  });
});

test('edit a paused tool call, then approve the edited version', async ({ page }) => {
  await arrangePausedRun();
  await signInSeeded(page);

  await test.step('open the editor from the Activity card', async () => {
    await page.goto('/runs');
    await expect(page.getByText(/requests? needs? your attention/)).toBeVisible({ timeout: 20_000 });
    await selectFreshApprovalRow(page);
    await page.getByRole('button', { name: 'Edit', exact: true }).first().click();
    await expect(
      page.locator('p:visible', { hasText: 'Change what the request will do' }).first(),
    ).toBeVisible({ timeout: 15_000 });
  });

  await test.step('change the content that will be written', async () => {
    // Two layouts mount the editor (compact + full); only one is visible.
    const content = page.locator('#arg-content:visible');
    const before = await content.inputValue();
    await content.fill(`${before}\n${EDIT_MARKER}\n`);
  });

  await test.step('approve the edit; the edited file lands', async () => {
    await page.getByRole('button', { name: 'Approve', exact: true }).last().click();
    await expect(page.getByText('Response sent')).toBeVisible({ timeout: 15_000 });
    await expect.poll(summaryText, { timeout: 60_000 }).toContain(EDIT_MARKER);
  });
});
