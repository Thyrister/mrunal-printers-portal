import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import type { PermissionKey, User } from '../types';
import { authApi } from '../api/auth';

interface AuthState {
  user: User | null;
  loading: boolean;
  /** Whether the signed-in user holds the permission. */
  can: (permission: PermissionKey) => boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState>({
  user: null,
  loading: true,
  can: () => false,
  login: async () => {},
  logout: () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchUser = useCallback(async () => {
    const token = localStorage.getItem('access_token');
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const u = await authApi.me();
      setUser(u);
    } catch {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUser();
  }, [fetchUser]);

  // Pick up permission changes an admin makes without waiting for a reload.
  const loggedIn = !!user;
  useEffect(() => {
    if (!loggedIn) return;
    const refresh = () => authApi.me().then(setUser).catch(() => undefined);
    const timer = window.setInterval(refresh, 60_000);
    window.addEventListener('focus', refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', refresh);
    };
  }, [loggedIn]);

  const can = useCallback(
    (permission: PermissionKey) => !!user?.permissions?.includes(permission),
    [user],
  );

  const login = async (email: string, password: string) => {
    const tokens = await authApi.login(email, password);
    localStorage.setItem('access_token', tokens.access_token);
    localStorage.setItem('refresh_token', tokens.refresh_token);
    const u = await authApi.me();
    setUser(u);
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, can, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
