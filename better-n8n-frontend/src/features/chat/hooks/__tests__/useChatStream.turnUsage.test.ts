// @vitest-environment jsdom
/**
 * The running turn's cost (B12). `turn_usage` is cumulative on the server, so
 * each frame replaces the last, and the meter goes when the turn is done (the
 * saved message carries the final figure).
 */
import { describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';

import { useChatStream } from '../useChatStream';

describe('useChatStream · turn_usage', () => {
  it('keeps the latest frame, not a sum', () => {
    const { result } = renderHook(() => useChatStream());
    expect(result.current.live.turnUsage).toBeNull();

    act(() => result.current.applyEvent({
      type: 'turn_usage', tokens: 120, cost_usd: '0.000100', cost_source: 'estimated',
    }));
    act(() => result.current.applyEvent({
      type: 'turn_usage', tokens: 300, cost_usd: '0.000250', cost_source: 'estimated',
    }));
    expect(result.current.live.turnUsage).toEqual({
      tokens: 300, costUsd: '0.000250', costSource: 'estimated',
    });
  });

  it('clears when the turn is done', () => {
    const { result } = renderHook(() => useChatStream());
    act(() => result.current.applyEvent({
      type: 'turn_usage', tokens: 10, cost_usd: '0.000010', cost_source: 'billed',
    }));
    act(() => result.current.applyEvent({ type: 'done' }));
    expect(result.current.live.turnUsage).toBeNull();
  });
});
