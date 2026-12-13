// @vitest-environment jsdom
/**
 * An expired token during a chat stream (an approval or an answer) refreshes
 * once and sends again, and a refused refresh is the only thing that ends the
 * session. Before this, the stream reader had no refresh at all, so the card
 * was lost to "sign-in expired" with the answer unsent.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import axios from 'axios';
import { streamSse, StreamRequestError } from '../sse';
import { tokenManager, setUnauthorizedCallback } from '../client';

const okStream = () =>
  new Response('data: {"type":"done"}\n\n', {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  });

describe('streamSse and an expired access token', () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let onUnauthorized: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.clear();
    tokenManager.setTokens('old-access', 'refresh-1');
    onUnauthorized = vi.fn(() => tokenManager.clearTokens());
    setUnauthorizedCallback(onUnauthorized);
    fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('refreshes once after a 401 and sends the same body again', async () => {
    fetchMock
      .mockResolvedValueOnce(new Response('{}', { status: 401 }))
      .mockResolvedValueOnce(okStream());
    const refresh = vi
      .spyOn(axios, 'post')
      .mockResolvedValue({ data: { access: 'new-access', refresh: 'refresh-2' } });
    const events: unknown[] = [];

    await streamSse({
      path: '/chat/sessions/1/message/stream/',
      body: { content: 'Approve', approve_tool_call: 'call-1' },
      onEvent: (e) => events.push(e),
    });

    expect(refresh).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [, retry] = fetchMock.mock.calls[1];
    expect((retry as RequestInit).headers).toMatchObject({ Authorization: 'Bearer new-access' });
    expect((retry as RequestInit).body).toBe(
      JSON.stringify({ content: 'Approve', approve_tool_call: 'call-1' }),
    );
    expect(events).toEqual([{ type: 'done' }]);
    expect(tokenManager.getRefreshToken()).toBe('refresh-2');
  });

  it('a refused refresh ends the session and fails as a sign-in error', async () => {
    fetchMock.mockResolvedValueOnce(new Response('{}', { status: 401 }));
    vi.spyOn(axios, 'post').mockRejectedValue(
      Object.assign(new Error('Request failed'), {
        isAxiosError: true,
        response: { status: 401 },
      }),
    );

    const failure = await streamSse({
      path: '/chat/sessions/1/message/stream/',
      body: {},
      onEvent: () => {},
    }).catch((err: unknown) => err);

    expect(failure).toBeInstanceOf(StreamRequestError);
    expect((failure as StreamRequestError).status).toBe(401);
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    expect(tokenManager.isAuthenticated()).toBe(false);
  });

  it('a network failure during the refresh keeps the session', async () => {
    fetchMock.mockResolvedValueOnce(new Response('{}', { status: 401 }));
    vi.spyOn(axios, 'post').mockRejectedValue(
      Object.assign(new Error('Network Error'), { isAxiosError: true }),
    );

    await expect(
      streamSse({ path: '/chat/sessions/1/message/stream/', body: {}, onEvent: () => {} }),
    ).rejects.toThrow('Network Error');

    expect(onUnauthorized).not.toHaveBeenCalled();
    expect(tokenManager.isAuthenticated()).toBe(true);
  });

  it('does not refresh for a guest stream', async () => {
    fetchMock.mockResolvedValueOnce(new Response('{}', { status: 401 }));
    const refresh = vi.spyOn(axios, 'post');

    await expect(
      streamSse({
        path: '/chat/guest/sessions/1/message/stream/',
        body: {},
        onEvent: () => {},
        authenticated: false,
      }),
    ).rejects.toBeInstanceOf(StreamRequestError);

    expect(refresh).not.toHaveBeenCalled();
  });
});
