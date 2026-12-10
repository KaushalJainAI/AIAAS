import { describe, expect, it } from 'vitest';

import { pendingFromMetadata } from '../useChatStream';

// C3: a reload must rebuild the approval/question card from the paused
// message's saved metadata instead of leaving only "Waiting for your answer."
describe('pendingFromMetadata (C3)', () => {
  it('rebuilds an approval card from a saved pause', () => {
    const restored = pendingFromMetadata({
      awaiting_approval: true,
      pending_pause: {
        kind: 'approval',
        call_id: 'call-9',
        tool: 'gmail_send_message',
        args: { to: 'a@example.com' },
        detail: { title: 'Send email' },
      },
    });
    expect(restored.pendingToolCall?.call_id).toBe('call-9');
    expect(restored.pendingToolCall?.tool).toBe('gmail_send_message');
    expect(restored.pendingQuestion).toBeNull();
  });

  it('rebuilds a question card from a saved pause', () => {
    const restored = pendingFromMetadata({
      awaiting_approval: true,
      pending_pause: {
        kind: 'question',
        call_id: 'q-1',
        tool: 'ask_user',
        spec: { question: 'Which mailbox?', options: [{ label: 'Work', value: 'work' }] },
      },
    });
    expect(restored.pendingToolCall).toBeNull();
    expect(restored.pendingQuestion?.call_id).toBe('q-1');
  });

  it('restores nothing when the message is not awaiting an answer', () => {
    const restored = pendingFromMetadata({
      pending_pause: { kind: 'approval', call_id: 'call-9', tool: 'x', args: {} },
    });
    expect(restored.pendingToolCall).toBeNull();
    expect(restored.pendingQuestion).toBeNull();
  });
});
