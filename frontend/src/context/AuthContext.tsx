"use client";

import React, { createContext, useCallback, useContext, useState, useEffect } from "react";
import { apiFetch, getApiBaseUrl } from "@/lib/api";
import { useTheme } from "@/context/ThemeContext";
import type { ProfileOutLike } from "./authHelpers";
import type { SettingsOverviewResponse } from "@/types/settings";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  account_status?: string;
  created_at: string;
  updated_at?: string | null;
}

interface AuthContextType {
  user: User | null;
  avatarUrl: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, full_name: string) => Promise<void>;
  logout: () => Promise<void>;
  checkAuth: () => Promise<void>;
  setAvatarUrl: (url: string | null) => void;
  updateUserLocal: (patch: Partial<User>) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function resolveAvatarFullUrl(relativeOrFull?: string | null): string | null {
  if (!relativeOrFull) return null;
  if (relativeOrFull.startsWith("http://") || relativeOrFull.startsWith("https://")) {
    return relativeOrFull;
  }
  const base = getApiBaseUrl();
  // getApiBaseUrl ends with /api/v1 while relativeOrFull may start with /api/v1
  const origin = base.replace(/\/api\/v1\/?$/, "");
  return `${origin}${relativeOrFull.startsWith("/") ? "" : "/"}${relativeOrFull}`;
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [avatarUrl, setAvatarUrlState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const { applyAppearancePreferences } = useTheme();

  const setAvatarUrl = useCallback((url: string | null) => {
    setAvatarUrlState(resolveAvatarFullUrl(url));
  }, []);

  const syncUserPreferences = useCallback(async () => {
    const [profRes, settingsRes] = await Promise.allSettled([
      apiFetch<ProfileOutLike>("/profile"),
      apiFetch<SettingsOverviewResponse>("/settings"),
    ]);
    if (profRes.status === "fulfilled" && profRes.value) {
      setAvatarUrlState(resolveAvatarFullUrl(profRes.value.avatar_url || null));
    }
    if (settingsRes.status === "fulfilled" && settingsRes.value?.appearance) {
      applyAppearancePreferences(settingsRes.value.appearance);
    }
  }, [applyAppearancePreferences]);

  const checkAuth = useCallback(async () => {
    try {
      const data = await apiFetch<User>("/auth/me");
      setUser(data);
      await syncUserPreferences();
    } catch {
      setUser(null);
      setAvatarUrlState(null);
    } finally {
      setIsLoading(false);
    }
  }, [syncUserPreferences]);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  const login = async (email: string, password: string) => {
    const data = await apiFetch<User>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(data);
    await syncUserPreferences();
  };

  const register = async (email: string, password: string, full_name: string) => {
    const data = await apiFetch<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    });
    setUser(data);
    await syncUserPreferences();
  };

  const logout = async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
      setAvatarUrlState(null);
    }
  };

  const updateUserLocal = useCallback((patch: Partial<User>) => {
    setUser((prev) => (prev ? { ...prev, ...patch } : prev));
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        avatarUrl,
        isLoading,
        login,
        register,
        logout,
        checkAuth,
        setAvatarUrl,
        updateUserLocal,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
