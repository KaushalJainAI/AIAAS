/**
 * Flow 4: see the live turn cost and the cost breakdown (B12, H-194).
 *
 * "what time is it" runs the clock tool, and the scripted model's second
 * pass waits 4s (`e2e/script.py::delay_for`), which is the window where
 * the live meter ("… so far") must be visible. When the turn finishes, the
 * receipt carries the final figure as its own button (the turn has more
 * than one cost part: the answer and the suggested follow-ups); clicking
 * it opens the per-part breakdown.
 */
import { expect, test } from '@playwright/test';

import { composer, sendChat, signInSeeded } from './helpers/flows';

test('live turn cost, then the breakdown on the reply', async ({ page }) => {
  await signInSeeded(page);
  await page.goto('/ai-chat');
  await expect(composer(page)).toBeVisible({ timeout: 30_000 });

  await test.step('ask the time (the clock turn has a slow second pass)', async () => {
    await sendChat(page, 'what time is it');
  });

  await test.step('the live cost meter counts while the turn runs', async () => {
    await expect(page.getByText(/so far$/)).toBeVisible({ timeout: 20_000 });
  });

  await test.step('the answer lands', async () => {
    await expect(page.getByText(/It is the time the clock tool just returned/))
      .toBeVisible({ timeout: 30_000 });
  });

  await test.step('open the cost breakdown on the reply', async () => {
    // Wait for the turn to be fully done (the composer's Send button is
    // back): the answer text lands before the follow-ups call finishes,
    // and clicking during that window races the final reconciliation.
    await expect(page.getByRole('button', { name: 'Send message' })).toBeVisible({
      timeout: 30_000,
    });
    const costButton = page.locator('button[title="What this cost is made of"]');
    await expect(costButton).toBeVisible({ timeout: 20_000 });
    await costButton.click();
    const parts = page.getByText(/Answer ·/);
    if (!(await parts.isVisible().catch(() => false))) {
      await costButton.click();
    }
    await expect(parts).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/Suggested follow-ups ·/)).toBeVisible();
  });
});
