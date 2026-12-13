/**
 * Flow 6: undo a reply's change (H-171..H-173).
 *
 * A Weekly reporter run (arranged paused, approved in Activity) writes
 * `notes/weekly-summary.md`. Its run detail in Activity carries the change
 * set: "Undo changes…" opens the sheet, "Undo 1 change" puts the file back
 * (it was created, so: gone), and the row reads "Undone".
 */
import { expect, test } from '@playwright/test';

import {
  arrangePausedWeeklyRun, fileTextByName, pollApi, seededApi, selectFreshApprovalRow, signInSeeded,
} from './helpers/flows';

test('undo a run change from Activity', async ({ page }) => {
  const api = await seededApi();
  let executionId = '';
  try {
    executionId = await arrangePausedWeeklyRun(api);
    await signInSeeded(page);

    await test.step('approve the paused write in Activity', async () => {
      await page.goto('/runs');
      await expect(page.getByText(/requests? needs? your attention/)).toBeVisible({ timeout: 20_000 });
      await selectFreshApprovalRow(page);
      await page.getByRole('button', { name: 'Approve', exact: true }).last().click();
      await expect(page.getByText('Response sent')).toBeVisible({ timeout: 15_000 });
    });

    await test.step('the run completes and the file exists', async () => {
      await pollApi(api, `/api/logs/executions/${executionId}/`,
        (b: { status: string }) => b.status === 'completed', { timeoutMs: 90_000 });
      await expect.poll(() => fileTextByName(api, 'weekly-summary.md'), { timeout: 30_000 })
        .toContain('Weekly summary');
    });
  } finally {
    await api.dispose();
  }

  await test.step('open the run and undo its change', async () => {
    // The run detail is owned by the History tab (`?run=` there), so open
    // this run's detail directly: ?tab=history&run=<execution id>.
    await page.goto(`/runs?tab=history&run=${executionId}`);
    await expect(page.getByText(/Changes \(\d+\)/)).toBeVisible({ timeout: 30_000 });
    await page.getByRole('button', { name: 'Undo changes…' }).click();
    await expect(page.getByText('Undo what this run changed')).toBeVisible();
    await page.getByRole('button', { name: /Undo \d+ change/ }).click();
    await expect(page.getByText('Undone').first()).toBeVisible({ timeout: 30_000 });
  });
});
