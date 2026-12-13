// @vitest-environment jsdom
/**
 * A failed profile read at start-up signs the user out only when the server
 * refused the session (a 401 after the refresh). A network blip or a 5xx keeps
 * the tokens and is retried, so a reload on a flaky connection is not a logout.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const { getProfile } = vi.hoisted(() => ({ getProfile: vi.fn() }));
vi.mock('../../api/auth', () => ({
  authService: { getProfile: (...args: unknown[]) => getProfile(...args) },
}));

import { AuthProvider } from '../AuthContext';
import { tokenManager } from '../../api/client';

const user = { id: 7, email: 'a@example.com', name: 'A' };

function networkError() {
  return Object.assign(new Error('Network Error'), { isAxiosError: true });
}

function refused() {
  return Object.assign(new Error('Unauthorized'), {
    isAxiosError: true,
    response: { status: 401 },
  });
}

function renderProvider() {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <span>app</span>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe('the profile read at start-up', () => {
  beforeEach(() => {
    localStorage.clear();
    getProfile.mockReset();
    tokenManager.setTokens('access-1', 'refresh-1');
  });

  it('keeps the session through a network error and signs in once the server answers', async () => {
    getProfile.mockRejectedValueOnce(networkError()).mockResolvedValueOnce(user);

    renderProvider();

    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2), { timeout: 4000 });
    expect(tokenManager.getAccessToken()).toBe('access-1');
    expect(tokenManager.getRefreshToken()).toBe('refresh-1');
  });

  it('does not clear the tokens on a 5xx at start-up', async () => {
    getProfile.mockRejectedValue(
      Object.assign(new Error('Server Error'), { isAxiosError: true, response: { status: 503 } }),
    );

    renderProvider();

    await waitFor(() => expect(getProfile).toHaveBeenCalled());
    expect(tokenManager.getAccessToken()).toBe('access-1');
  });

  it('signs out when the server refuses the session', async () => {
    getProfile.mockRejectedValue(refused());

    renderProvider();

    await waitFor(() => expect(tokenManager.isAuthenticated()).toBe(false));
    expect(getProfile).toHaveBeenCalledTimes(1);
  });
});
