/**
 * Flow 2: send a chat message and see the streamed answer.
 *
 * The scripted model answers over the real SSE stream
 * (`e2e/script.py` GREETING); this flow proves the browser renders what the
 * server streams, token frames and all.
 */
import { expect, test } from '@playwright/test';

import { composer, sendChat, signInSeeded } from './helpers/flows';

test('send a chat message and see the streamed answer', async ({ page }) => {
  await signInSeeded(page);
  await page.goto('/ai-chat');
  await expect(composer(page)).toBeVisible({ timeout: 30_000 });

  await test.step('send the greeting phrase', async () => {
    await sendChat(page, 'say hello');
  });

  await test.step('the streamed answer arrives', async () => {
    await expect(
      page.getByText('Hello from the scripted model. This answer came over the real stream.'),
    ).toBeVisible({ timeout: 30_000 });
  });
});
