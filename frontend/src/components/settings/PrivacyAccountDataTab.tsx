"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Download,
  Lock,
  Save,
  Trash2,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import type { PrivacyPreferences, ProfileVisibility } from "@/types/settings";

interface Props {
  privacy: PrivacyPreferences;
  onRefresh: () => Promise<void>;
}

export default function PrivacyAccountDataTab({ privacy, onRefresh }: Props) {
  const router = useRouter();
  const { logout } = useAuth();

  const [form, setForm] = useState<PrivacyPreferences>(privacy);
  const [savingPrivacy, setSavingPrivacy] = useState(false);
  const [exporting, setExporting] = useState(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  const [deleting, setDeleting] = useState(false);

  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setForm(privacy);
  }, [privacy]);

  const handleSavePrivacy = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setSavingPrivacy(true);
    try {
      await apiFetch("/settings/privacy", {
        method: "PUT",
        body: JSON.stringify(form),
      });
      await onRefresh();
      setSuccessMsg("Privacy settings updated and enforced on backend endpoints.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save privacy settings.");
    } finally {
      setSavingPrivacy(false);
    }
  };

  const handleExportData = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setExporting(true);
    try {
      const data = await apiFetch<Record<string, unknown>>("/settings/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "interviewready-personal-data.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setSuccessMsg("Your personal data export JSON has been downloaded.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to export personal data.");
    } finally {
      setExporting(false);
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (deleteConfirmText.trim() !== "DELETE MY ACCOUNT") {
      setErrorMsg("Type 'DELETE MY ACCOUNT' exactly to confirm permanent deletion.");
      return;
    }
    setDeleting(true);
    try {
      await apiFetch("/settings/delete-account", {
        method: "POST",
        body: JSON.stringify({
          current_password: deletePassword,
          confirmation_text: deleteConfirmText.trim(),
        }),
      });
      await logout();
      router.push("/register");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Account deletion failed.");
      setDeleting(false);
    }
  };

  const visibilityOptions: { id: ProfileVisibility; title: string; desc: string }[] = [
    { id: "private", title: "Private (Recommended)", desc: "Only you can view your profile and avatar. External requests return 403 Forbidden." },
    { id: "students_only", title: "Authenticated Students", desc: "Signed-in platform users can view shared profile sections." },
    { id: "public", title: "Public Portfolio", desc: "Public profile endpoint shares allowed fields according to the toggles below." },
  ];

  const inputCls =
    "w-full px-3.5 py-2.5 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-rose-500/30 text-[#202B38] dark:text-slate-100";

  return (
    <div className="space-y-6">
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

      {/* Privacy Controls */}
      <form onSubmit={handleSavePrivacy} className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
            <Lock className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Privacy & Visibility Controls
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              All visibility and redaction rules are enforced directly on backend profile APIs.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {visibilityOptions.map((opt) => {
            const selected = form.profile_visibility === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => setForm((f) => ({ ...f, profile_visibility: opt.id }))}
                className={`p-4 rounded-xl border text-left transition space-y-1.5 ${
                  selected
                    ? "border-[#123E63] dark:border-[#F5A623] bg-[#123E63]/5 dark:bg-[#1E3A5F]/50 ring-2 ring-[#123E63]/20 dark:ring-[#F5A623]/25"
                    : "border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
                }`}
              >
                <p className="text-sm font-bold text-[#202B38] dark:text-slate-100">{opt.title}</p>
                <p className="text-xs text-[#64748B] dark:text-slate-400">{opt.desc}</p>
              </button>
            );
          })}
        </div>

        <div className="space-y-2.5">
          {[
            {
              key: "show_personal_info" as const,
              title: "Show Bio & Location on Shared Profile",
              desc: "Email address, phone number, and date of birth always remain hidden from external viewers.",
            },
            {
              key: "show_social_links" as const,
              title: "Display Social & Professional Links",
              desc: "Include GitHub, LinkedIn, portfolio, and website links when profile is shared.",
            },
            {
              key: "show_performance_stats" as const,
              title: "Display Coding & Interview Performance Summary",
              desc: "Allow shared profile viewers to inspect solved counts and readiness percentage.",
            },
            {
              key: "allow_ai_personalization" as const,
              title: "Personalized Learning & AI Coaching",
              desc: "Allow platform modules to tailor recommendations based on your skill gaps.",
            },
            {
              key: "allow_analytics_sharing" as const,
              title: "Contribute Anonymized Aggregate Benchmarking",
              desc: "Opt in to aggregated cohort statistics without personally identifiable information.",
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
                onChange={(e) => setForm((f) => ({ ...f, [item.key]: e.target.checked }))}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-[#123E63]"
              />
            </label>
          ))}
        </div>

        <button
          type="submit"
          disabled={savingPrivacy}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-sm font-semibold disabled:opacity-60 transition"
        >
          <Save className="w-4 h-4" />
          <span>{savingPrivacy ? "Saving..." : "Save Privacy Preferences"}</span>
        </button>
      </form>

      {/* Personal Data Export */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
            Export Your Personal Data
          </h3>
          <p className="text-xs text-[#64748B] dark:text-slate-400 mt-1">
            Download a structured JSON archive of your profile, settings, resumes, ATS scans, coding submissions, interviews, and milestones.
          </p>
        </div>
        <button
          type="button"
          disabled={exporting}
          onClick={handleExportData}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-[#123E63] dark:border-amber-300 text-[#123E63] dark:text-amber-300 hover:bg-[#123E63]/5 text-xs font-bold shrink-0"
        >
          <Download className="w-4 h-4" />
          <span>{exporting ? "Preparing Export..." : "Download Data JSON"}</span>
        </button>
      </div>

      {/* Danger Zone: Account Deletion */}
      <div className="rounded-2xl border border-rose-300 dark:border-rose-800/60 bg-rose-50/70 dark:bg-rose-950/20 p-5 sm:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
            <div>
              <h3 className="text-base font-bold text-rose-800 dark:text-rose-300">
                Delete Account Permanently
              </h3>
              <p className="text-xs text-rose-700/90 dark:text-rose-300/80 mt-0.5">
                Permanently deletes your account, profile, uploaded resumes, avatar photo, coding submissions, interview history, and learning progress. This action cannot be undone.
              </p>
            </div>
          </div>
          {!deleteOpen && (
            <button
              type="button"
              onClick={() => setDeleteOpen(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shrink-0"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Request Account Deletion</span>
            </button>
          )}
        </div>

        {deleteOpen && (
          <form onSubmit={handleDeleteAccount} className="pt-4 border-t border-rose-200 dark:border-rose-800/50 space-y-3 max-w-lg">
            <div>
              <label htmlFor="delete-pw" className="block text-xs font-semibold text-rose-800 dark:text-rose-200 mb-1">
                Confirm Your Current Password
              </label>
              <input
                id="delete-pw"
                type="password"
                required
                value={deletePassword}
                onChange={(e) => setDeletePassword(e.target.value)}
                placeholder="Enter current password"
                className={inputCls}
              />
            </div>
            <div>
              <label htmlFor="delete-phrase" className="block text-xs font-semibold text-rose-800 dark:text-rose-200 mb-1">
                Type <code className="font-mono font-bold">DELETE MY ACCOUNT</code> to confirm
              </label>
              <input
                id="delete-phrase"
                type="text"
                required
                value={deleteConfirmText}
                onChange={(e) => setDeleteConfirmText(e.target.value)}
                placeholder="DELETE MY ACCOUNT"
                className={inputCls}
              />
            </div>
            <div className="flex flex-wrap gap-2.5">
              <button
                type="submit"
                disabled={deleting}
                className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold disabled:opacity-60"
              >
                {deleting ? "Deleting Account..." : "Permanently Delete Account"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setDeleteOpen(false);
                  setDeletePassword("");
                  setDeleteConfirmText("");
                }}
                className="px-4 py-2 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-white dark:bg-[#111F31] text-xs font-semibold"
              >
                Cancel
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
