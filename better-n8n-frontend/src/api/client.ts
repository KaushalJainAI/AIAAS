/**
 * API Client Configuration
 * 
 * Central axios instance with interceptors for auth, error handling, and refresh.
 */

import axios from 'axios';
import type { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios';

import { API_ORIGIN } from '../lib/origins';

/**
 * API base. Same-origin (`/api`) in the web build — nginx.conf proxies it in
 * the image and vite.config.ts in `npm run dev`, so it needs no configuration.
 * A build served from elsewhere (the mobile app) sets `VITE_API_ORIGIN`; see
 * `lib/origins.ts`.
 */
export const API_URL = `${API_ORIGIN}/api`;

// Token storage keys
const ACCESS_TOKEN_KEY = 'access_token';
const REFRESH_TOKEN_KEY = 'refresh_token';

// Create axios instance
const apiClient: AxiosInstance = axios.create({
  baseURL: API_URL,
  timeout: 300000, // 5 minutes to accommodate Deep Research and long LLM responses
  headers: {
    'Content-Type': 'application/json',
  },
});

// Auth failure callback
let unauthorizedCallback: (() => void) | null = null;

export const setUnauthorizedCallback = (callback: () => void) => {
  unauthorizedCallback = callback;
};

// Token management
export const tokenManager = {
  getAccessToken: (): string | null => localStorage.getItem(ACCESS_TOKEN_KEY),
  getRefreshToken: (): string | null => localStorage.getItem(REFRESH_TOKEN_KEY),
  
  setTokens: (access: string, refresh: string): void => {
    localStorage.setItem(ACCESS_TOKEN_KEY, access);
    localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
  },
  
  clearTokens: (): void => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
  
  isAuthenticated: (): boolean => !!localStorage.getItem(ACCESS_TOKEN_KEY),
};

/**
 * Only a 401 means the credentials are no good. A network failure or a 5xx
 * says nothing about the session, so it must not sign anyone out.
 */
export function isAuthFailure(err: unknown): boolean {
  return axios.isAxiosError(err) && err.response?.status === 401;
}

/** Ends the session: forget the tokens and tell the app (which clears its caches). */
export function endSession(): void {
  tokenManager.clearTokens();
  if (unauthorizedCallback) {
    unauthorizedCallback();
  } else if (!window.location.pathname.includes('/login')) {
    window.location.href = '/login';
  }
}

let refreshInFlight: Promise<string> | null = null;

/**
 * Trades the stored refresh token for a new access token.
 *
 * One refresh at a time: the API interceptor and the chat stream both call
 * this when a token has expired, and two refreshes would each spend the
 * rotated refresh token. Rejects when there is no refresh token or the server
 * refuses it.
 */
export function refreshAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = tokenManager.getRefreshToken();
      if (!refreshToken) throw new Error('No refresh token');
      const response = await axios.post(`${API_URL}/auth/token/refresh/`, {
        refresh: refreshToken,
      });
      const { access, refresh } = response.data;
      tokenManager.setTokens(access, refresh || refreshToken);
      return access as string;
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

// Request interceptor - add auth token
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = tokenManager.getAccessToken();
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor - handle errors and token refresh
let isRefreshing = false;
let failedQueue: Array<{
  resolve: (token: string) => void;
  reject: (error: Error) => void;
}> = [];

const processQueue = (error: Error | null, token: string | null = null) => {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token!);
    }
  });
  failedQueue = [];
};

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    const requestUrl = originalRequest?.url || '';
    
    // Check if this is an auth endpoint (login, register, etc.) - don't redirect on 401 for these
    const isAuthEndpoint = requestUrl.includes('/auth/login') ||
                           requestUrl.includes('/auth/register') ||
                           requestUrl.includes('/auth/token/refresh');

    // Guest endpoints are public — never redirect or attempt refresh on auth errors.
    const isGuestEndpoint = requestUrl.includes('/chat/guest/');

    // Handle 401 - try to refresh token (but not for auth/guest endpoints)
    if (error.response?.status === 401 && !originalRequest._retry && !isAuthEndpoint && !isGuestEndpoint) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        })
          .then((token) => {
            if (originalRequest.headers) {
              originalRequest.headers.Authorization = `Bearer ${token}`;
            }
            return apiClient(originalRequest);
          })
          .catch((err) => Promise.reject(err));
      }

      originalRequest._retry = true;
      isRefreshing = true;

if (!tokenManager.getRefreshToken()) {
        endSession();
        return Promise.reject(error);
      }

      try {
        const access = await refreshAccessToken();
        processQueue(null, access);

        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${access}`;
        }
        return apiClient(originalRequest);
      } catch (refreshError) {
        processQueue(refreshError as Error, null);
        // Only a refused refresh ends the session. A network blip or a 5xx
        // leaves the tokens in place, so the request can simply be tried again.
        if (isAuthFailure(refreshError)) {
          endSession();
        }
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    // Re-reject the original AxiosError so callers can inspect status / response.
    // Attach a normalized `.message` for convenience without losing the original shape.
    const detail = (error.response?.data as { detail?: string })?.detail;
    if (detail) {
      error.message = detail;
    }
    return Promise.reject(error);
  }
);

export default apiClient;

// Helper for API errors
export interface ApiError {
  message: string;
  status?: number;
  details?: Record<string, string[]>;
}

export function handleApiError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    return {
      message: (error.response?.data as { detail?: string })?.detail || error.message,
      status: error.response?.status,
      details: (error.response?.data as { errors?: Record<string, string[]> })?.errors,
    };
  }
  return { message: String(error) };
}

/**
 * A save that must reach the server even when the page is closing.
 *
 * `fetch` with `keepalive` outlives the document (an axios/XHR request is
 * cancelled when the tab goes away), so an edit typed just before close is
 * not lost. The browser caps all keepalive bodies at 64 KB together; a larger
 * body goes through axios as an ordinary request instead. Errors look like
 * axios errors (`response.status`), so callers' 412 handling is unchanged.
 */
export const KEEPALIVE_MAX_BYTES = 60 * 1024;

export async function keepaliveRequest<T>(config: {
  method: 'PATCH' | 'POST';
  url: string;
  data: unknown;
  headers?: Record<string, string>;
}): Promise<T> {
  const json = JSON.stringify(config.data ?? {});
  if (new TextEncoder().encode(json).length > KEEPALIVE_MAX_BYTES) {
    const r = await apiClient.request<T>({
      method: config.method,
      url: config.url,
      data: config.data,
      headers: config.headers,
    });
    return r.data;
  }
  const token = tokenManager.getAccessToken();
  const res = await fetch(`${API_URL}${config.url}`, {
    method: config.method,
    keepalive: true,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...config.headers,
    },
    body: json,
  });
  const text = await res.text();
  let data: unknown;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const detail = (data as { detail?: string; error?: string } | undefined)?.error
      ?? (data as { detail?: string } | undefined)?.detail;
    throw Object.assign(new Error(detail || `Request failed with ${res.status}`), {
      response: { status: res.status, data },
    });
  }
  return data as T;
}
