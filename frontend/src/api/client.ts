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

interface PageMeta {
  page: number;
  limit: number;
  totalItems: number;
  totalPages: number;
}

/** Success envelope around every `/api/v1` body; `meta` is set on paginated lists only. */
interface ApiEnvelope<T> {
  success: boolean;
  message: string;
  data: T;
  meta: PageMeta | null;
}

export interface Page<T> {
  items: T[];
  meta: PageMeta;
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

/** Send one request and return the response once it is known to be successful. */
async function send(
  path: string,
  { method = 'GET', body }: RequestOptions = {},
  accessToken?: string,
): Promise<Response> {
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
    // Backend error contract: {"message", "error": {"code", "details", "request_id"}, ...}
    const failure = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      failure?.error?.code ?? 'HTTP_ERROR',
      failure?.message ?? `Request failed (${response.status}).`,
    );
  }
  return response;
}

/** One request to `/api/v1`, without any session handling. Resolves to the envelope's `data`. */
export async function rawRequest<T>(
  path: string,
  options?: RequestOptions,
  accessToken?: string,
): Promise<T> {
  const response = await send(path, options, accessToken);
  // 204 responses have no envelope.
  if (response.status === 204) return undefined as T;
  return ((await response.json()) as ApiEnvelope<T>).data;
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

/** Run a request with the session's token; renews an expired one once and retries. */
async function withSession<T>(request: (accessToken: string) => Promise<T>): Promise<T> {
  const session = getSession();
  if (!session) throw sessionExpired();

  try {
    return await request(session.accessToken);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) throw err;
  }

  // Concurrent 401s must share one refresh: the second use of a token is rejected.
  pendingRefresh ??= refreshAccessToken().finally(() => {
    pendingRefresh = null;
  });
  return request(await pendingRefresh);
}

/** Authenticated request; resolves to the envelope's `data`. */
export function apiRequest<T>(path: string, options?: RequestOptions): Promise<T> {
  return withSession((accessToken) => rawRequest<T>(path, options, accessToken));
}

/** Authenticated GET of a paginated list, keeping its `meta`. */
export function apiPageRequest<T>(path: string): Promise<Page<T>> {
  return withSession(async (accessToken) => {
    const response = await send(path, {}, accessToken);
    const { data, meta } = (await response.json()) as ApiEnvelope<T[]> & { meta: PageMeta };
    return { items: data, meta };
  });
}
