export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: string;
}

export interface Session {
  accessToken: string;
  refreshToken: string;
  user: AuthUser;
}

const SESSION_KEY = 'raqeeb_session';
// Written by the old mock login; it holds no tokens, so it is only cleaned up.
const LEGACY_SESSION_KEY = 'raqeeb_admin_session';

function parseSession(raw: string | null): Session | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    return parsed?.accessToken && parsed?.refreshToken && parsed?.user?.email ? parsed : null;
  } catch {
    return null;
  }
}

export function getSession(): Session | null {
  return parseSession(
    sessionStorage.getItem(SESSION_KEY) ?? localStorage.getItem(SESSION_KEY),
  );
}

/** "Remember me" keeps the session in localStorage; otherwise it ends with the tab. */
export function startSession(session: Session, rememberMe: boolean): void {
  clearSession();
  (rememberMe ? localStorage : sessionStorage).setItem(SESSION_KEY, JSON.stringify(session));
}

/** Update the session in whichever storage it already lives in. */
export function updateSession(changes: Partial<Session>): void {
  const current = getSession();
  if (!current) return;
  const storage = sessionStorage.getItem(SESSION_KEY) ? sessionStorage : localStorage;
  storage.setItem(SESSION_KEY, JSON.stringify({ ...current, ...changes }));
}

export function clearSession(): void {
  for (const storage of [localStorage, sessionStorage]) {
    storage.removeItem(SESSION_KEY);
    storage.removeItem(LEGACY_SESSION_KEY);
  }
}
