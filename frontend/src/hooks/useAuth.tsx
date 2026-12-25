import React, { createContext, useContext, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { TokenResponse, User } from "../types";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem("autoops_token")
  );
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const fetchMe = async () => {
      if (!token) {
        setUser(null);
        setLoading(false);
        return;
      }
      try {
        const res = await apiClient.get<User>("/auth/me");
        setUser(res.data);
      } catch {
        localStorage.removeItem("autoops_token");
        setToken(null);
        setUser(null);
      } finally {
        setLoading(false);
      }
    };
    fetchMe();
  }, [token]);

  const login = async (email: string, password: string) => {
    const res = await apiClient.post<TokenResponse>("/auth/login", { email, password });
    localStorage.setItem("autoops_token", res.data.access_token);
    setToken(res.data.access_token);
    const me = await apiClient.get<User>("/auth/me");
    setUser(me.data);
  };

  const register = async (email: string, fullName: string, password: string) => {
    await apiClient.post("/auth/register", {
      email,
      full_name: fullName,
      password,
    });
    await login(email, password);
  };

  const logout = async () => {
    try {
      await apiClient.post("/auth/logout");
    } catch {
      // Ignore logout network error and still clear local state
    } finally {
      localStorage.removeItem("autoops_token");
      setToken(null);
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
