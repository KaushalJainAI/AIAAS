/**
 * A save that must survive the page closing goes out as a keepalive fetch,
 * with the same auth and If-Match as the ordinary axios save, and a refused
 * save surfaces as an axios-shaped error so the editors' 412 handling holds.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { keepaliveRequest } from '../client';

describe('keepaliveRequest', () => {
  beforeEach(() => {
    const store = new Map<string, string>([['access_token', 'tok']]);
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: (k: string) => void store.delete(k),
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('sends a keepalive PATCH with the access token and If-Match', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ updated_at: 'next' }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    const out = await keepaliveRequest<{ updated_at: string }>({
      method: 'PATCH',
      url: '/inference/documents/7/content/',
      data: { content: 'hello' },
      headers: { 'If-Match': 'prev' },
    });

    expect(out.updated_at).toBe('next');
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/inference\/documents\/7\/content\/$/);
    expect(init.keepalive).toBe(true);
    expect(init.method).toBe('PATCH');
    expect(init.body).toBe(JSON.stringify({ content: 'hello' }));
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe('Bearer tok');
    expect(headers['If-Match']).toBe('prev');
  });

  it('rejects a refused save with an axios-shaped status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ error: 'changed' }), { status: 412 })),
    );

    await expect(
      keepaliveRequest({ method: 'POST', url: '/inference/documents/7/draft/', data: {} }),
    ).rejects.toMatchObject({ response: { status: 412 } });
  });
});
