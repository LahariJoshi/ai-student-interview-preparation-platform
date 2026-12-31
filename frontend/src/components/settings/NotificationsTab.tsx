"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Bell, CheckCircle2, Info, Save } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import type { NotificationDeliveryStatus, NotificationPreferences } from "@/types/settings";

interface Props {
  notifications: NotificationPreferences;
  deliveryStatus: NotificationDeliveryStatus;
  onRefresh: () => Promise<void>;
}

const ITEMS: {
  key: keyof NotificationPreferences;
  title: string;
  description: string;
}[] = [
  {
    key: "notify_learning_recommendations",
    title: "Learning Recommendation Updates",
    description: "Highlight newly generated weak-topic focus areas and roadmap milestones.",
  },
  {
    key: "notify_coding_reminders",
    title: "Coding Practice Reminders",
    description: "Periodic nudges to maintain daily coding streaks and revisit unsolved problems.",
  },
  {
    key: "notify_interview_reminders",
    title: "Interview Preparation Reminders",
    description: "Reminders to schedule technical and behavioral AI mock interview sessions.",
  },
  {
    key: "notify_resume_updates",
    title: "Resume & ATS Readiness Alerts",
    description: "Status alerts after resume verification and ATS skill-gap scans.",
  },
  {
    key: "notify_product_announcements",
    title: "Platform Updates & New Features",
    description: "Occasional notes on new problem sets, analytics, and sandbox upgrades.",
  },
];

export default function NotificationsTab({ notifications, deliveryStatus, onRefresh }: Props) {
  const [prefs, setPrefs] = useState<NotificationPreferences>(notifications);
  const [saving, setSaving] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setPrefs(notifications);
  }, [notifications]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setSaving(true);
    try {
      await apiFetch("/settings/notifications", {
        method: "PUT",
        body: JSON.stringify(prefs),
      });
      await onRefresh();
      setSuccessMsg("Notification preferences saved to your account.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save notification settings.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
      <div className="flex items-center gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
        <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
          <Bell className="w-4 h-4" />
        </div>
        <div>
          <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
            Notification Preferences
          </h3>
          <p className="text-xs text-[#8993A0] dark:text-slate-400">
            Choose which preparation updates you want enabled for your student account.
          </p>
        </div>
      </div>

      {/* Transparent Server Delivery Status */}
      <div
        className={`p-3.5 rounded-xl border text-xs flex items-start gap-2.5 ${
          deliveryStatus.email_delivery_available
            ? "bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800/40 text-emerald-800 dark:text-emerald-300"
            : "bg-amber-50 dark:bg-amber-900/20 border-amber-200 dark:border-amber-800/40 text-amber-800 dark:text-amber-300"
        }`}
      >
        <Info className="w-4 h-4 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold">
            Email Delivery: {deliveryStatus.email_delivery_available ? "Configured" : "Not Configured"} •
            Push Delivery: {deliveryStatus.push_delivery_available ? "Active" : "Not Configured"}
          </p>
          <p>{deliveryStatus.note}</p>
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

      <form onSubmit={handleSave} className="space-y-3">
        {ITEMS.map((item) => (
          <label
            key={item.key}
            className="flex items-start justify-between gap-4 p-4 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B] cursor-pointer hover:border-[#123E63]/40 transition"
          >
            <div>
              <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">
                {item.title}
              </p>
              <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                {item.description}
              </p>
            </div>
            <input
              type="checkbox"
              checked={prefs[item.key]}
              onChange={(e) => setPrefs((p) => ({ ...p, [item.key]: e.target.checked }))}
              className="mt-1 h-4 w-4 rounded border-slate-300 text-[#123E63] focus:ring-[#123E63]"
            />
          </label>
        ))}

        <div className="pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-sm font-semibold disabled:opacity-60 transition"
          >
            <Save className="w-4 h-4" />
            <span>{saving ? "Saving..." : "Save Notification Preferences"}</span>
          </button>
        </div>
      </form>
    </div>
  );
}
