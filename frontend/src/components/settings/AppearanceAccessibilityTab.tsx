"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Monitor, Moon, Palette, Save, Sun } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useTheme } from "@/context/ThemeContext";
import type { AppearancePreferences, ThemePreference } from "@/types/settings";

interface Props {
  appearance: AppearancePreferences;
  onRefresh: () => Promise<void>;
}

export default function AppearanceAccessibilityTab({ appearance, onRefresh }: Props) {
  const { applyAppearancePreferences } = useTheme();
  const [form, setForm] = useState<AppearancePreferences>(appearance);
  const [saving, setSaving] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setForm(appearance);
  }, [appearance]);

  const updateLocalPreview = (patch: Partial<AppearancePreferences>) => {
    const next = { ...form, ...patch };
    setForm(next);
    applyAppearancePreferences(next);
    setSuccessMsg(null);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setSaving(true);
    try {
      const saved = await apiFetch<AppearancePreferences>("/settings/appearance", {
        method: "PUT",
        body: JSON.stringify(form),
      });
      applyAppearancePreferences(saved);
      await onRefresh();
      setSuccessMsg("Appearance and accessibility preferences saved.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save appearance preferences.");
    } finally {
      setSaving(false);
    }
  };

  const themeOptions: { id: ThemePreference; title: string; subtitle: string; icon: React.ReactNode }[] = [
    { id: "light", title: "Light Mode", subtitle: "Crisp daylight surfaces", icon: <Sun className="w-5 h-5 text-amber-500" /> },
    { id: "dark", title: "Dark Mode", subtitle: "Low-glare navy night palette", icon: <Moon className="w-5 h-5 text-sky-400" /> },
    { id: "system", title: "System Preference", subtitle: "Matches your OS theme", icon: <Monitor className="w-5 h-5 text-[#123E63] dark:text-amber-300" /> },
  ];

  return (
    <form onSubmit={handleSave} className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-6">
      <div className="flex items-center gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
        <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
          <Palette className="w-4 h-4" />
        </div>
        <div>
          <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
            Appearance & Accessibility
          </h3>
          <p className="text-xs text-[#8993A0] dark:text-slate-400">
            Preferences apply immediately across all workspace pages and persist across logins.
          </p>
        </div>
      </div>

      {successMsg && (
        <div role="status" className="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm font-medium flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div role="alert" className="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm font-medium flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="space-y-3">
        <p className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
          Color Theme
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {themeOptions.map((opt) => {
            const active = form.theme_preference === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => updateLocalPreview({ theme_preference: opt.id })}
                className={`p-4 rounded-xl border text-left transition space-y-2 ${
                  active
                    ? "border-[#123E63] dark:border-[#F5A623] bg-[#123E63]/5 dark:bg-[#1E3A5F]/50 ring-2 ring-[#123E63]/20 dark:ring-[#F5A623]/25"
                    : "border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
                }`}
              >
                <div className="flex items-center justify-between">
                  {opt.icon}
                  {active && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#123E63] dark:bg-[#F5A623] text-white dark:text-[#0D3557]">
                      Active
                    </span>
                  )}
                </div>
                <div>
                  <p className="text-sm font-bold text-[#202B38] dark:text-slate-100">{opt.title}</p>
                  <p className="text-xs text-[#64748B] dark:text-slate-400">{opt.subtitle}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      <div className="space-y-3">
        <p className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
          Accessibility & Interface Preferences
        </p>
        {[
          {
            key: "reduced_motion" as const,
            title: "Reduced Motion",
            desc: "Minimize non-essential transitions and UI animations.",
          },
          {
            key: "high_contrast" as const,
            title: "Enhanced Border Contrast",
            desc: "Strengthen card and form control borders for easier visual separation.",
          },
          {
            key: "compact_mode" as const,
            title: "Compact Text Density",
            desc: "Slightly tighten body typography scale for dense tables and code views.",
          },
        ].map((item) => (
          <label
            key={item.key}
            className="flex items-start justify-between gap-4 p-4 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B] cursor-pointer"
          >
            <div>
              <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">{item.title}</p>
              <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">{item.desc}</p>
            </div>
            <input
              type="checkbox"
              checked={form[item.key]}
              onChange={(e) => updateLocalPreview({ [item.key]: e.target.checked })}
              className="mt-1 h-4 w-4 rounded border-slate-300 text-[#123E63]"
            />
          </label>
        ))}
      </div>

      <button
        type="submit"
        disabled={saving}
        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-sm font-semibold disabled:opacity-60 transition"
      >
        <Save className="w-4 h-4" />
        <span>{saving ? "Saving..." : "Save Appearance Preferences"}</span>
      </button>
    </form>
  );
}
