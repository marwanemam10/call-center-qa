import { ApiError, apiRequest, rawRequest, type TokenPair } from './client';
import type { AuthUser, Session } from './session';

interface MeResponse {
  id: number;
  full_name: string;
  email: string;
  role: string;
}

function toAuthUser(me: MeResponse): AuthUser {
  return { id: me.id, name: me.full_name, email: me.email, role: me.role };
}

export async function login(email: string, password: string): Promise<Session> {
  const pair = await rawRequest<TokenPair>('/auth/login', {
    method: 'POST',
    body: { email, password },
  });
  // Login succeeds for any active user; /me is what enforces the supervisor role.
  const me = await rawRequest<MeResponse>('/auth/me', {}, pair.access_token);
  return {
    accessToken: pair.access_token,
    refreshToken: pair.refresh_token,
    user: toAuthUser(me),
  };
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  return toAuthUser(await apiRequest<MeResponse>('/auth/me'));
}

/** Revoke a session's refresh token on the server. */
export async function revokeSession({ accessToken, refreshToken }: Session): Promise<void> {
  const revoke = (access: string, refresh: string) =>
    rawRequest<void>('/auth/logout', { method: 'POST', body: { refresh_token: refresh } }, access);

  try {
    await revoke(accessToken, refreshToken);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) throw err;
    // /logout needs a live access token, so renew an expired one first.
    const pair = await rawRequest<TokenPair>('/auth/refresh', {
      method: 'POST',
      body: { refresh_token: refreshToken },
    });
    await revoke(pair.access_token, pair.refresh_token);
  }
}
