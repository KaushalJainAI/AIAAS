/**
 * Flow 9: open a file in the side pane; open a deck in Slides.
 *
 * The seeded library (`e2e/seed.py`) holds `Project brief.md` and
 * `Launch plan.pptx`. Opening the brief shows its text in the preview
 * pane; opening the deck shows the rendered slides ("Launch plan",
 * "What ships") — the same preview the Slides app draws.
 *
 * Widths differ in how a preview is summoned: on desktop the pane follows
 * selection as soon as the row is clicked; on a phone a tap only selects,
 * and the preview is the row's Preview action (its menu shortcut is
 * Space, which is what the spec sends after selecting — the touch menu
 * entry and this shortcut call the same `setPreviewDoc`). Assertions use
 * `:visible` locators because both layouts mount the preview and hide the
 * one that does not apply.
 */
import { expect, test, type Page } from '@playwright/test';

import { signInSeeded } from './helpers/flows';

function visibleText(page: Page, text: RegExp) {
  return page.locator(':visible').filter({ hasText: text }).first();
}

async function openRowPreview(page: Page, name: string, openedText: RegExp): Promise<void> {
  const row = page.getByRole('row').filter({ hasText: name }).first();
  await row.click();
  try {
    await expect(visibleText(page, openedText)).toBeVisible({ timeout: 10_000 });
    return;
  } catch {
    // Phone: the tap only selected the row. Space is the Preview shortcut
    // (the row menu's "Preview · Space" entry calls the same action).
    await page.keyboard.press(' ');
    await expect(visibleText(page, openedText)).toBeVisible({ timeout: 30_000 });
  }
}

test('open a file in the side pane, then a deck', async ({ page }) => {
  await signInSeeded(page);
  await page.goto('/documents');

  await test.step('open Project brief.md', async () => {
    await openRowPreview(page, 'Project brief.md', /Launch the new onboarding flow/);
  });

  await test.step('open Launch plan.pptx in Slides and see its slides', async () => {
    await page.keyboard.press('Escape'); // close the phone preview, if any
    const deckRow = page.getByRole('row').filter({ hasText: 'Launch plan.pptx' }).first();
    // Activating the row is the one gesture both widths share: a
    // double-click (double-tap on phones) opens the deck in Slides.
    await deckRow.dblclick();
    await expect(visibleText(page, /What ships/)).toBeVisible({ timeout: 30_000 });
  });
});
