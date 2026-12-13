/**
 * Flow 10: create an agent from a template and save it.
 *
 * Explore (Templates) → pick the first template that can be installed →
 * the install dialog (rename it so the saved agent is recognisably this
 * flow's) → Install lands in the builder → change the name there and
 * Save changes → the change sticks (reload still shows it).
 */
import { expect, test } from '@playwright/test';

import { signInSeeded } from './helpers/flows';

test('create an agent from a template and save it', async ({ page }) => {
  await signInSeeded(page);
  const name = `Flow template agent ${Date.now()}`;

  await test.step('open Explore and choose a template', async () => {
    await page.goto('/templates');
    const use = page.getByRole('button', { name: /Use this template/ }).first();
    await expect(use).toBeVisible({ timeout: 30_000 });
    await use.click();
  });

  await test.step('install it under this flow’s name', async () => {
    await expect(page.getByRole('heading', { name: /Install/ })).toBeVisible({ timeout: 15_000 });
    const nameInput = page.getByLabel(/name/i).first();
    await nameInput.fill(name);
    await page.getByRole('button', { name: 'Install', exact: true }).click();
    await expect(page).toHaveURL(/\/agents\/\d+/, { timeout: 30_000 });
  });

  await test.step('rename in the builder and save', async () => {
    // The builder remounts its form while its queries settle, and typing
    // raced that on the phone run (half the suffix landed). Set the whole
    // value at once, by role (the name box is the first textbox), then
    // prove the saved value by reloading.
    const edited = `${name} (flow)`;
    const builderName = page.getByRole('textbox').first();
    await expect(builderName).toBeVisible({ timeout: 30_000 });
    // Controlled React input + a form that remounts while its queries
    // settle: neither fill nor a single typing pass reliably sticks on
    // every viewport, so select-all + type, and retry until the value
    // actually holds.
    for (let attempt = 0; attempt < 4; attempt++) {
      await builderName.click();
      await builderName.press('Control+A');
      await builderName.pressSequentially(edited, { delay: 40 });
      if ((await builderName.inputValue()) === edited) break;
    }
    await expect(builderName).toHaveValue(edited, { timeout: 15_000 });
    await page.getByRole('button', { name: 'Save changes' }).first().click();
    await expect(page.getByText(/saved/i).first()).toBeVisible({ timeout: 20_000 }).catch(() => {
      // Some saves are silent; the reload below is the assertion that counts.
    });
    await page.reload();
    await expect(page.getByRole('textbox').first()).toHaveValue(edited, { timeout: 30_000 });
  });
});
