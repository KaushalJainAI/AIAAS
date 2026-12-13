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
 *
 * The file assertion polls the run to completion first (the write lands
 * before the run closes), then the file text — the shape flow 6 uses. The
 * cold first-resume cost on a fresh runner is absorbed by the arrange
 * helper's warmup cycle (see helpers/flows.ts `warmResumePath`).
 */
import { expect, test } from '@playwright/test';

import {
  arrangePausedWeeklyRun, fileTextByName, pollApi, seededApi, selectFreshApprovalRow, signInSeeded,
} from './helpers/flows';

const EDIT_MARKER = 'Edited by the flow test before approving.';

test.describe.configure({ mode: 'serial' });

test('approve a paused tool call from Activity', async ({ page }) => {
  const api = await seededApi();
  try {
    const executionId = await arrangePausedWeeklyRun(api);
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
      await pollApi(api, `/api/logs/executions/${executionId}/`,
        (b: { status: string }) => b.status === 'completed', { timeoutMs: 90_000 });
      await expect.poll(() => fileTextByName(api, 'weekly-summary.md'), { timeout: 30_000 })
        .toContain('Weekly summary');
      await expect.poll(() => fileTextByName(api, 'weekly-summary.md'), { timeout: 10_000 })
        .not.toContain(EDIT_MARKER);
    });
  } finally {
    await api.dispose();
  }
});

test('edit a paused tool call, then approve the edited version', async ({ page }) => {
  const api = await seededApi();
  try {
    const executionId = await arrangePausedWeeklyRun(api);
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
      await pollApi(api, `/api/logs/executions/${executionId}/`,
        (b: { status: string }) => b.status === 'completed', { timeoutMs: 90_000 });
      await expect.poll(() => fileTextByName(api, 'weekly-summary.md'), { timeout: 30_000 })
        .toContain(EDIT_MARKER);
    });
  } finally {
    await api.dispose();
  }
});
