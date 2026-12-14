import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const IDLE_TIMEOUT_MS = 10 * 60 * 1000; // 10 minutes

export interface SessionUser {
  authenticated: boolean;
  role: "voter" | "admin" | "approver";
  sub: string;
  full_name?: string | null;
  exp?: number;
}

interface SessionContextValue {
  user: SessionUser | null;
  loading: boolean;
  inMemoryToken: string | null;
  setAuthenticatedUser: (user: SessionUser, token?: string) => void;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [inMemoryToken, setInMemoryToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshSession = useCallback(async () => {
    try {
      const headers: Record<string, string> = {};
      if (inMemoryToken) {
        headers["Authorization"] = `Bearer ${inMemoryToken}`;
      }
      const res = await fetch(`${API_BASE}/api/session/me`, {
        credentials: "include",
        headers,
      });
      if (res.ok) {
        const data = await res.json();
        setUser({ authenticated: true, role: data.role, sub: data.sub, exp: data.exp });
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [inMemoryToken]);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const logout = useCallback(async () => {
    try {
      await fetch(`${API_BASE}/api/session/logout`, {
        method: "POST",
        credentials: "include",
      });
    } catch {
      // ignore
    }
    setInMemoryToken(null);
    setUser(null);
  }, []);

  // Automatic logout on idle
  useEffect(() => {
    if (!user) return;
    let timer = window.setTimeout(() => {
      logout();
    }, IDLE_TIMEOUT_MS);

    const resetTimer = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        logout();
      }, IDLE_TIMEOUT_MS);
    };

    window.addEventListener("mousemove", resetTimer);
    window.addEventListener("keydown", resetTimer);
    window.addEventListener("click", resetTimer);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("mousemove", resetTimer);
      window.removeEventListener("keydown", resetTimer);
      window.removeEventListener("click", resetTimer);
    };
  }, [user, logout]);

  const setAuthenticatedUser = useCallback((u: SessionUser, token?: string) => {
    if (token) setInMemoryToken(token);
    setUser(u);
    setLoading(false);
  }, []);

  return (
    <SessionContext.Provider
      value={{ user, loading, inMemoryToken, setAuthenticatedUser, refreshSession, logout }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useOptionalSession() {
  return useContext(SessionContext);
}

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used within SessionProvider");
  return ctx;
}
