"use client";

import React, { useEffect, useState } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "@/context/ThemeContext";
import type { ThemePreference } from "@/types/settings";

const THEME_OPTIONS: {
  id: ThemePreference;
  label: string;
  title: string;
  icon: typeof Sun;
}[] = [
  { id: "light", label: "Light", title: "Use Light theme", icon: Sun },
  { id: "dark", label: "Dark", title: "Use Dark theme", icon: Moon },
  { id: "system", label: "System", title: "Follow system theme", icon: Monitor },
];

export default function AuthThemeSwitcher() {
  const { themePreference, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const activePreference: ThemePreference = mounted ? themePreference : "light";

  return (
    <div
      role="radiogroup"
      aria-label="Theme preference"
      className="inline-flex items-center gap-1 p-1 rounded-full bg-white/90 dark:bg-[#111F31]/90 border border-[#E5E9EF] dark:border-[#1E324B] shadow-sm backdrop-blur-sm transition-colors"
    >
      {THEME_OPTIONS.map((opt) => {
        const Icon = opt.icon;
        const active = activePreference === opt.id;
        return (
          <button
            key={opt.id}
            type="button"
            role="radio"
            aria-checked={active}
            aria-label={opt.title}
            title={opt.title}
            onClick={() => setTheme(opt.id)}
            className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623] ${
              active
                ? "bg-[#123E63] dark:bg-[#1B5685] text-white shadow-xs"
                : "text-[#505D6F] dark:text-slate-300 hover:text-[#123E63] dark:hover:text-white hover:bg-slate-100 dark:hover:bg-[#172A42]"
            }`}
          >
            <Icon
              className={`w-3.5 h-3.5 shrink-0 ${
                active ? "text-[#F5A623]" : ""
              }`}
            />
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}
