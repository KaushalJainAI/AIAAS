/**
 * Auth Context
 * 
 * Global authentication state and methods.
 */

import { useState, useEffect, useCallback, useMemo, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { authService } from '../api/auth';
import { tokenManager, setUnauthorizedCallback, isAuthFailure } from '../api/client';
import { abortAllChatRuns } from '../lib/chatRuns';
import { claimAccountData, clearAccountQueries, forgetAccountData } from '../lib/accountData';

import { AuthContext } from './authState';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const { data: user = null, isLoading, refetch } = useQuery({
    queryKey: ['authProfile'],
    queryFn: async () => {
      if (!tokenManager.isAuthenticated()) {
        return null;
      }
      try {
        const userData = await authService.getProfile();
        // Before any page reads the chat's stored content: if another account
        // wrote it, it is forgotten here (`lib/accountData.ts`).
        claimAccountData(userData.id);
        return userData;
      } catch (err) {
        console.error('Operation failed', err);
        // Only a refused session is signed out. The API client has already
        // tried a refresh by the time a 401 gets here. A network blip or a
        // 5xx keeps the tokens and is thrown, so react-query retries it below.
        if (isAuthFailure(err)) {
          tokenManager.clearTokens();
          return null;
        }
        throw err;
      }
    },
    staleTime: 5 * 60 * 1000,
    retry: (failureCount, err) => !isAuthFailure(err) && failureCount < 4,
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8000),
  });

  const isAuthenticated = !!user;

  useEffect(() => {
    // Set up 401 handling
    setUnauthorizedCallback(() => {
      // A chat stream outlives the page that started it (`lib/chatRuns.ts`),
      // so signing out has to stop it here or it keeps writing into the next
      // user's session.
      abortAllChatRuns();
      forgetAccountData();
      clearAccountQueries(queryClient);
      tokenManager.clearTokens();
    });
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => {
    setError(null);
    try {
      const response = await authService.login({ email, password });
      claimAccountData(response.user.id);
      clearAccountQueries(queryClient);
      queryClient.setQueryData(['authProfile'], response.user);
      // The sign-in answer has no `email_verified` (U5 banner); the profile does.
      void queryClient.invalidateQueries({ queryKey: ['authProfile'] });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Login failed';
      setError(message);
      throw err;
    }
  }, [queryClient]);

  const register = useCallback(async (email: string, password: string, name?: string) => {
    setError(null);
    try {
      // U4: signup does not sign anyone in; the answer is "check your email".
      const response = await authService.register({ email, password, name });
      return response.message;
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Registration failed';
      setError(message);
      throw err;
    }
  }, []);

  const googleLogin = useCallback(async (code: string) => {
    setError(null);
    try {
      const response = await authService.googleLogin(code);
      claimAccountData(response.user.id);
      clearAccountQueries(queryClient);
      queryClient.setQueryData(['authProfile'], response.user);
      // The sign-in answer has no `email_verified` (U5 banner); the profile does.
      void queryClient.invalidateQueries({ queryKey: ['authProfile'] });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Google login failed';
      setError(message);
      throw err;
    }
  }, [queryClient]);

  const logout = useCallback(async () => {
    abortAllChatRuns();
    try {
      await authService.logout();
    } finally {
      // The next person on this browser must not see this one's conversations:
      // neither the copies kept for a fast reload nor the in-memory query cache.
      forgetAccountData();
      clearAccountQueries(queryClient);
    }
  }, [queryClient]);

  const refreshUser = useCallback(async () => {
    await refetch();
  }, [refetch]);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  // Memoised: this provider sits above every route, so an unstable value made
  // each of its renders a re-render of every screen that reads auth.
  const value = useMemo(
    () => ({
      user,
      isAuthenticated,
      isLoading,
      error,
      login,
      register,
      googleLogin,
      logout,
      refreshUser,
      clearError,
    }),
    [user, isAuthenticated, isLoading, error, login, register, googleLogin,
     logout, refreshUser, clearError],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

