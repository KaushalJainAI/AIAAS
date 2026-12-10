/**
 * Flow 1: sign in and land on chat.
 *
 * The whole point of the exercise: the login form, filled by a person, with
 * the seeded account — no API shortcut. Landing is the chat composer.
 */
import { expect, test } from '@playwright/test';

import { SEEDED, composer } from './helpers/flows';

test('sign in and land on chat', async ({ page }) => {
  await test.step('open the login page', async () => {
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
  });

  await test.step('sign in with the seeded account', async () => {
    await page.getByLabel('Email').fill(SEEDED.email);
    await page.getByLabel('Password').fill(SEEDED.password);
    await page.getByRole('button', { name: 'Sign in' }).click();
  });

  await test.step('land on chat', async () => {
    await expect(page).toHaveURL(/\/ai-chat/, { timeout: 15_000 });
    await expect(composer(page)).toBeVisible({ timeout: 30_000 });
  });
});
