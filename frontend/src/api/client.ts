import { clearSession, getSession, updateSession } from './session';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(
  /\/+$/,
  '',
);

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

/** `status` is 0 when the server could not be reached at all. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
}

/** One request to `/api/v1`, without any session handling. */
export async function rawRequest<T>(
  path: string,
  { method = 'GET', body }: RequestOptions = {},
  accessToken?: string,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Could not reach the server.');
  }

  if (!response.ok) {
    // Backend error contract: {"error": {"code", "message", "details", "request_id"}}
    const error = (await response.json().catch(() => null))?.error;
    throw new ApiError(
      response.status,
      error?.code ?? 'HTTP_ERROR',
      error?.message ?? `Request failed (${response.status}).`,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

let onSessionExpired: () => void = () => {};

export function setSessionExpiredHandler(handler: () => void): void {
  onSessionExpired = handler;
}

function sessionExpired(): ApiError {
  return new ApiError(401, 'UNAUTHORIZED', 'Your session has expired. Please sign in again.');
}

let pendingRefresh: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  const usedToken = getSession()?.refreshToken;
  if (!usedToken) throw sessionExpired();

  try {
    const pair = await rawRequest<TokenPair>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: usedToken },
    });
    // Signed out (or in as someone else) while refreshing: don't revive the old session.
    if (getSession()?.refreshToken !== usedToken) throw sessionExpired();
    updateSession({ accessToken: pair.access_token, refreshToken: pair.refresh_token });
    return pair.access_token;
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) throw err;
    const current = getSession();
    // Refresh tokens are single-use, so another tab may have just rotated this one.
    if (current && current.refreshToken !== usedToken) return current.accessToken;
    if (current) {
      clearSession();
      onSessionExpired();
    }
    throw sessionExpired();
  }
}

/** Authenticated request; renews an expired access token once and retries. */
export async function apiRequest<T>(path: string, options?: RequestOptions): Promise<T> {
  const session = getSession();
  if (!session) throw sessionExpired();

  try {
    return await rawRequest<T>(path, options, session.accessToken);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) throw err;
  }

  // Concurrent 401s must share one refresh: the second use of a token is rejected.
  pendingRefresh ??= refreshAccessToken().finally(() => {
    pendingRefresh = null;
  });
  return rawRequest<T>(path, options, await pendingRefresh);
}
