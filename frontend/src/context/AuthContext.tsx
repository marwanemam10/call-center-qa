import React, { createContext, useContext, useEffect, useState } from 'react';
import * as authApi from '../api/auth';
import { ApiError, setSessionExpiredHandler } from '../api/client';
import {
  clearSession,
  getSession,
  startSession,
  updateSession,
  type AuthUser,
} from '../api/session';

type LoginResult = { success: true; user: AuthUser } | { success: false; error: string };

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  login: (email: string, password: string, rememberMe: boolean) => Promise<LoginResult>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function loginErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 0) {
      return 'Could not reach the server. Make sure the backend is running and try again.';
    }
    if (err.status === 403) return 'This account does not have supervisor access.';
    if (err.status < 500) return err.message;
  }
  return 'Something went wrong while signing in. Please try again.';
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(() => getSession()?.user ?? null);

  // The stored user is shown immediately, then confirmed with the server.
  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null));

    const restored = getSession();
    if (!restored) return;
    const isSameUser = () => getSession()?.user.id === restored.user.id;

    authApi
      .fetchCurrentUser()
      .then((current) => {
        if (!isSameUser()) return;
        updateSession({ user: current });
        setUser(current);
      })
      .catch((err) => {
        // An expired session is handled by the API client; an outage keeps the user signed in.
        if (err instanceof ApiError && err.status === 403 && isSameUser()) {
          clearSession();
          setUser(null);
        }
      });
  }, []);

  const login = async (
    email: string,
    password: string,
    rememberMe: boolean,
  ): Promise<LoginResult> => {
    try {
      const session = await authApi.login(email.trim(), password);
      startSession(session, rememberMe);
      setUser(session.user);
      return { success: true, user: session.user };
    } catch (err) {
      return { success: false, error: loginErrorMessage(err) };
    }
  };

  const logout = () => {
    const session = getSession();
    clearSession();
    setUser(null);
    // Best effort: the user is signed out locally even if the server is unreachable.
    if (session) authApi.revokeSession(session).catch(() => {});
  };

  return (
    <AuthContext.Provider value={{ user, isAuthenticated: !!user, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
