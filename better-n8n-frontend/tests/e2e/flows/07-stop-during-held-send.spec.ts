/**
 * Flow 7: stop a turn while a send is held; the send is cancelled (H-192).
 *
 * Chat delegates to the Messenger. The arrangement matters: since the A15
 * clamp (`agents/agent/runtime.py::lifted_autonomy`), a worker is never
 * wider than its delegator, so a full-autonomy Messenger delegated from an
 * Ask chat is clamped to Ask — its `message_send` PAUSES for approval
 * instead of queueing the held send, and the chat turn ends on the paused
 * run. The flow therefore arranges a Never-ask chat (API-created, the way
 * flow 3 arranges its paused run): delegation runs straight to the send,
 * the Slack note sits in the send window (20s here), and the worker stays
 * busy 30s after queueing it, so the chat turn is still running when the
 * person presses Stop. Behind the scenes the stop is stamped on the chat,
 * and at delivery time the hold is cancelled instead of sent
 * (messaging/holds.py `_stop_reason`): the run's page shows the row
 * settled as "Cancelled", never "Sent".
 *
 * The hold itself belongs to the run, not the chat composer, so the test
 * polls it over the API for timing (press Stop while it is held) and
 * asserts the outcome on the run's page.
 */
import { expect, test } from '@playwright/test';

import {
  API, composer, pollApi, seededApi, sendChat, signInSeeded,
} from './helpers/flows';

interface HoldRow {
  id: number;
  label: string;
  status: string;
}

test('stop during a held send cancels the send', async ({ page }) => {
  const api = await seededApi();
  let executionId = '';
  try {
    await test.step('arrange a Never-ask chat for the delegation', async () => {
      const created = await api.post(`${API}/api/chat/sessions/`, {
        data: {
          title: 'Tell the team',
          autonomy: 'full',
          llm_provider: 'openrouter',
          llm_model: 'deepseek/deepseek-v4.1-flash',
        },
      });
      expect(created.status(), 'creating the Never-ask chat').toBe(201);
      const { id } = (await created.json()) as { id: string };
      await signInSeeded(page);
      await page.goto(`/ai-chat?session=${id}`);
      await expect(composer(page)).toBeVisible({ timeout: 30_000 });
      // The mode badge is the tell that the session's Never-ask level stood.
      await expect(page.getByText('Never asks')).toBeVisible({ timeout: 30_000 });
    });

    await test.step('ask chat to delegate to the Messenger', async () => {
      await sendChat(page, 'ask the messenger to tell the team');
    });

    await test.step('wait until the send is held, then stop the turn', async () => {
      const held = await pollApi(api, '/api/messaging/holds/?status=held',
        (b: { holds: HoldRow[] }) => b.holds.some((h) => h.label.includes('#launch')),
        { timeoutMs: 90_000, intervalMs: 500 });
      const hold = held.holds.find((h) => h.label.includes('#launch'))!;
      await page.getByRole('button', { name: 'Stop generating' }).click();

      await test.step('the held send settles as cancelled, never sent', async () => {
        await pollApi(api, '/api/messaging/holds/',
          (b: { holds: HoldRow[] }) =>
            b.holds.some((h) => h.id === hold.id && h.status === 'cancelled'),
          { timeoutMs: 120_000, intervalMs: 1_000 });
      });
    });

    const executions = await pollApi(api, '/api/logs/executions/?limit=5',
      (b: { results: { workflow_name: string; execution_id: string }[] }) =>
        b.results.some((r) => r.workflow_name === 'Messenger'));
    executionId = executions.results.find((r) => r.workflow_name === 'Messenger')!.execution_id;
  } finally {
    await api.dispose();
  }

  await test.step('the run page shows the cancelled send', async () => {
    await page.goto(`/runs?tab=history&run=${executionId}`);
    const holds = page.getByLabel('Messages waiting to send');
    await expect(holds.getByText('Cancelled')).toBeVisible({ timeout: 30_000 });
    await expect(holds.getByText(/Sent ✓/)).toHaveCount(0);
  });
});
