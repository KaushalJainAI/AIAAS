/**
 * Flow 8: upload a scanned PDF and see it read (H-193; the vision call is
 * scripted).
 *
 * The fixture is a real image-only PDF (a picture of an invoice, no text
 * layer — generated with PIL, see fixtures/). Reading it is the OCR step:
 * the server rasterizes the page and asks the vision model, here scripted
 * to answer with the invoice text (`e2e/script.py::INVOICE_TEXT`). The
 * chat turn then quotes the total, which proves the page was read and its
 * words reached the chat model.
 */
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { expect, test } from '@playwright/test';

import { composer, sendChat, signInSeeded } from './helpers/flows';

const here = path.dirname(fileURLToPath(import.meta.url));

test('upload a scanned PDF and see it read', async ({ page }) => {
  await signInSeeded(page);
  await page.goto('/ai-chat');
  await expect(composer(page)).toBeVisible({ timeout: 30_000 });

  await test.step('attach the scanned invoice', async () => {
    // Desktop attaches straight from the composer; on a phone the attach
    // button hides below sm behind the "+" sheet ("More options" →
    // "Attach a file"). Either way the native chooser is what opens.
    const chooserPromise = page.waitForEvent('filechooser');
    const attach = page.getByLabel('Attach a file to this chat');
    if (await attach.isVisible().catch(() => false)) {
      await attach.click();
    } else {
      await page.getByLabel('More options').click();
      await page.getByText('Attach a file', { exact: true }).click();
    }
    const chooser = await chooserPromise;
    await chooser.setFiles(path.join(here, 'fixtures', 'scanned-invoice.pdf'));
    await expect(page.getByLabel('Files attached to this chat'))
      .toBeVisible({ timeout: 30_000 });
  });

  await test.step('ask what the invoice says', async () => {
    await sendChat(page, 'what does the invoice say');
  });

  await test.step('the answer quotes the scanned page', async () => {
    await expect(page.getByText(/1,250\.00/)).toBeVisible({ timeout: 90_000 });
    await expect(page.getByText(/Acme Supplies/)).toBeVisible();
  });
});
