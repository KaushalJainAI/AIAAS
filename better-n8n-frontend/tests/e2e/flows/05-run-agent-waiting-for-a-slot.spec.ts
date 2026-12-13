/**
 * Flow 5: run an agent and watch it in Activity, including "Waiting for a
 * slot".
 *
 * The account allows one run at a time (`RUNS_PER_USER_LIMIT=1` in the e2e
 * settings). The Slow researcher is started over the API to hold the slot
 * (its scripted reply waits 10s); then the Researcher is run from the
 * Agents page UI, and Activity must show it queued — "Waiting for a slot"
 * — until the slow run finishes and it runs to completion.
 */
import { expect, test } from '@playwright/test';

import { pollApi, seededApi, signInSeeded, startRunByName } from './helpers/flows';

test('run an agent in Activity, including Waiting for a slot', async ({ page }) => {
  const api = await seededApi();
  try {
    await test.step('fill the only run slot with the slow researcher', async () => {
      await pollApi(api, '/api/logs/executions/?limit=20',
        (b: { results: { status: string }[] }) =>
          !b.results.some((r) => r.status === 'running' || r.status === 'queued'),
        { timeoutMs: 120_000 });
      await startRunByName(api, 'Slow researcher', 'Research this slowly.');
    });
  } finally {
    await api.dispose();
  }

  await signInSeeded(page);

  await test.step('run the Researcher from the Agents page', async () => {
    await page.goto('/agents');
    const card = page
      .locator('article')
      .filter({ has: page.getByRole('heading', { name: 'Researcher', exact: true }) })
      .first();
    await card.getByRole('button', { name: 'Run' }).click();
    await expect(page.getByText('Run Researcher now')).toBeVisible();
    const dialog = page.getByRole('dialog', { name: 'Run Researcher' });
    await dialog.getByLabel('What should it do this time?')
      .fill('Find three facts about solar power.');
    await dialog.getByRole('button', { name: 'Run', exact: true }).click();
  });

  await test.step('Activity shows the queued run waiting for a slot', async () => {
    await expect(page).toHaveURL(/\/runs/, { timeout: 15_000 });
    await expect(page.getByText('Waiting for a slot')).toBeVisible({ timeout: 30_000 });
  });

  await test.step('once the slot frees, the run runs and completes', async () => {
    await expect(page.getByText('Waiting for a slot')).toBeHidden({ timeout: 90_000 });
  });
});
