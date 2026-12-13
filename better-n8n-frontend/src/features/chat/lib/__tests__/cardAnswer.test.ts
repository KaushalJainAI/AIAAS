/**
 * A pause card is only cleared once the server has taken the answer.
 *
 * Before this, approve/deny/answer cleared the card first, so a failed send
 * lost the card and the words typed into it. The first frame from the server
 * is the acceptance signal.
 */
import { describe, expect, it, vi } from 'vitest';
import type { SseEvent } from '@/api/sse';
import { clearOnAccepted } from '../cardAnswer';

const signal = new AbortController().signal;

describe('clearOnAccepted', () => {
  it('clears the card on the first frame, once, and passes every frame on', async () => {
    const clear = vi.fn();
    const received: SseEvent[] = [];
    const send = clearOnAccepted(async (onEvent) => {
      onEvent({ type: 'status' });
      onEvent({ type: 'token' });
    }, clear);

    await send((event) => received.push(event), signal);

    expect(clear).toHaveBeenCalledTimes(1);
    expect(received.map((e) => e.type)).toEqual(['status', 'token']);
  });

  it('keeps the card when the send fails before the server answers', async () => {
    const clear = vi.fn();
    const send = clearOnAccepted(async () => {
      throw new Error('Failed to fetch');
    }, clear);

    await expect(send(() => {}, signal)).rejects.toThrow('Failed to fetch');
    expect(clear).not.toHaveBeenCalled();
  });

  it('clears the card before a frame is folded, so a new pause in the same stream wins', async () => {
    const order: string[] = [];
    const send = clearOnAccepted(async (onEvent) => {
      onEvent({ type: 'pause' });
    }, () => order.push('clear'));

    await send((event) => order.push(`apply:${event.type}`), signal);

    expect(order).toEqual(['clear', 'apply:pause']);
  });
});
