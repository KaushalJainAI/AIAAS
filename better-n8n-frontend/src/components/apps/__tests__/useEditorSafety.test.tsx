// @vitest-environment jsdom
/**
 * The leave-and-return rules every file editor shares: a pending edit is
 * flushed once when the tab hides or the page closes, closing warns while an
 * edit is pending, and a focus check reloads only a file that changed
 * elsewhere while nothing was pending here.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook, cleanup } from '@testing-library/react';

const get = vi.fn();
vi.mock('../../../api/documents', () => ({ documentsService: { get: (...a: unknown[]) => get(...a) } }));

import { sameStamp, useEditorSafety } from '../useEditorSafety';

function hide() {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' });
  document.dispatchEvent(new Event('visibilitychange'));
}

function show() {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
  document.dispatchEvent(new Event('visibilitychange'));
}

describe('sameStamp', () => {
  it('treats Z and +00:00 as the same instant', () => {
    expect(sameStamp('2026-12-12T10:00:00Z', '2026-12-12T10:00:00+00:00')).toBe(true);
  });

  it('pads fractional seconds before comparing', () => {
    expect(sameStamp('2026-12-12T10:00:00.5Z', '2026-12-12T10:00:00.500000+00:00')).toBe(true);
  });

  it('sees a different instant as different', () => {
    expect(sameStamp('2026-12-12T10:00:00Z', '2026-12-12T10:00:01Z')).toBe(false);
  });
});

describe('useEditorSafety', () => {
  beforeEach(() => {
    get.mockReset();
  });

  afterEach(() => {
    cleanup();
    show();
  });

  it('flushes once when the tab hides and again on pagehide within the same moment', () => {
    const flush = vi.fn();
    const { unmount } = renderHook(() =>
      useEditorSafety({ docId: 1, pending: true, flush, etag: { current: 'a' }, onNewer: vi.fn() }),
    );
    hide();
    window.dispatchEvent(new Event('pagehide'));
    expect(flush).toHaveBeenCalledTimes(1);
    unmount();
  });

  it('warns before the page closes only while an edit is pending', () => {
    const { rerender, unmount } = renderHook(
      ({ pending }: { pending: boolean }) =>
        useEditorSafety({ docId: 1, pending, flush: vi.fn(), etag: { current: 'a' }, onNewer: vi.fn() }),
      { initialProps: { pending: false } },
    );
    const idle = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(idle);
    expect(idle.defaultPrevented).toBe(false);

    rerender({ pending: true });
    const busy = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(busy);
    expect(busy.defaultPrevented).toBe(true);
    unmount();
  });

  it('reloads when the file changed elsewhere and nothing is pending here', async () => {
    get.mockResolvedValue({ updated_at: '2026-12-12T11:00:00Z' });
    const onNewer = vi.fn();
    const { unmount } = renderHook(() =>
      useEditorSafety({
        docId: 4, pending: false, flush: vi.fn(), etag: { current: '2026-12-12T10:00:00Z' }, onNewer,
      }),
    );
    await act(async () => {
      window.dispatchEvent(new Event('focus'));
    });
    expect(get).toHaveBeenCalledWith(4);
    expect(onNewer).toHaveBeenCalledTimes(1);
    unmount();
  });

  it('does not reload when the stamp is unchanged', async () => {
    get.mockResolvedValue({ updated_at: '2026-12-12T10:00:00+00:00' });
    const onNewer = vi.fn();
    const { unmount } = renderHook(() =>
      useEditorSafety({
        docId: 4, pending: false, flush: vi.fn(), etag: { current: '2026-12-12T10:00:00Z' }, onNewer,
      }),
    );
    await act(async () => {
      window.dispatchEvent(new Event('focus'));
    });
    expect(onNewer).not.toHaveBeenCalled();
    unmount();
  });
});
