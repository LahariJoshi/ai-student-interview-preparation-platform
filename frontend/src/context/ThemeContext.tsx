"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { AppearancePreferences, ThemePreference } from "@/types/settings";

export type ThemeMode = "light" | "dark";

interface ThemeContextValue {
  /** Resolved active visual theme ("light" | "dark") */
  theme: ThemeMode;
  /** Stored user preference ("light" | "dark" | "system") */
  themePreference: ThemePreference;
  reducedMotion: boolean;
  highContrast: boolean;
  compactMode: boolean;
  setTheme: (mode: ThemePreference) => void;
  toggleTheme: () => void;
  applyAppearancePreferences: (prefs: Partial<AppearancePreferences>) => void;
}

const DEFAULT_APPEARANCE: AppearancePreferences = {
  theme_preference: "system",
  reduced_motion: false,
  high_contrast: false,
  compact_mode: false,
};

const ThemeContext = createContext<ThemeContextValue>({
  theme: "light",
  themePreference: "system",
  reducedMotion: false,
  highContrast: false,
  compactMode: false,
  setTheme: () => {},
  toggleTheme: () => {},
  applyAppearancePreferences: () => {},
});

const STORAGE_KEY = "interviewready_theme";
const APPEARANCE_STORAGE_KEY = "interviewready_appearance_v1";

function resolveSystemTheme(): ThemeMode {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return "light";
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function resolvePreference(pref: ThemePreference): ThemeMode {
  if (pref === "light" || pref === "dark") return pref;
  return resolveSystemTheme();
}

function applyDomClasses(resolved: ThemeMode, prefs: AppearancePreferences) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.classList.toggle("reduced-motion", Boolean(prefs.reduced_motion));
  root.classList.toggle("high-contrast", Boolean(prefs.high_contrast));
  root.classList.toggle("compact-mode", Boolean(prefs.compact_mode));
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [prefs, setPrefs] = useState<AppearancePreferences>(DEFAULT_APPEARANCE);
  const [resolvedTheme, setResolvedTheme] = useState<ThemeMode>("light");

  const persistLocal = useCallback((next: AppearancePreferences) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, next.theme_preference);
      window.localStorage.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage access errors in restricted contexts
    }
  }, []);

  useEffect(() => {
    let initial: AppearancePreferences = { ...DEFAULT_APPEARANCE };
    try {
      const savedBundle = window.localStorage.getItem(APPEARANCE_STORAGE_KEY);
      if (savedBundle) {
        const parsed = JSON.parse(savedBundle);
        if (parsed && typeof parsed === "object") {
          initial = {
            theme_preference:
              parsed.theme_preference === "light" ||
              parsed.theme_preference === "dark" ||
              parsed.theme_preference === "system"
                ? parsed.theme_preference
                : "system",
            reduced_motion: Boolean(parsed.reduced_motion),
            high_contrast: Boolean(parsed.high_contrast),
            compact_mode: Boolean(parsed.compact_mode),
          };
        }
      } else {
        const legacy = window.localStorage.getItem(STORAGE_KEY);
        if (legacy === "dark" || legacy === "light" || legacy === "system") {
          initial.theme_preference = legacy;
        } else {
          // Preserve classic light default when no preference was saved yet
          initial.theme_preference = "light";
        }
      }
    } catch {
      initial.theme_preference = "light";
    }

    const resolved = resolvePreference(initial.theme_preference);
    setPrefs(initial);
    setResolvedTheme(resolved);
    applyDomClasses(resolved, initial);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const handleChange = () => {
      if (prefs.theme_preference === "system") {
        const resolved = resolveSystemTheme();
        setResolvedTheme(resolved);
        applyDomClasses(resolved, prefs);
      }
    };
    mq.addEventListener("change", handleChange);
    return () => mq.removeEventListener("change", handleChange);
  }, [prefs]);

  const applyAppearancePreferences = useCallback(
    (partial: Partial<AppearancePreferences>) => {
      setPrefs((prev) => {
        const next: AppearancePreferences = {
          ...prev,
          ...partial,
        };
        const resolved = resolvePreference(next.theme_preference);
        setResolvedTheme(resolved);
        applyDomClasses(resolved, next);
        persistLocal(next);
        return next;
      });
    },
    [persistLocal]
  );

  const setTheme = useCallback(
    (mode: ThemePreference) => {
      applyAppearancePreferences({ theme_preference: mode });
    },
    [applyAppearancePreferences]
  );

  const toggleTheme = useCallback(() => {
    setTheme(resolvedTheme === "dark" ? "light" : "dark");
  }, [resolvedTheme, setTheme]);

  return (
    <ThemeContext.Provider
      value={{
        theme: resolvedTheme,
        themePreference: prefs.theme_preference,
        reducedMotion: prefs.reduced_motion,
        highContrast: prefs.high_contrast,
        compactMode: prefs.compact_mode,
        setTheme,
        toggleTheme,
        applyAppearancePreferences,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
