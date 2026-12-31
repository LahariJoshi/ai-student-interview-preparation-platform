"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Laptop,
  LogOut,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import type { ActiveSessionInfo } from "@/types/settings";

interface Props {
  sessions: ActiveSessionInfo[];
  onRefresh: () => Promise<void>;
}

function evaluatePasswordStrength(pw: string): { score: number; label: string; color: string } {
  if (!pw) return { score: 0, label: "Enter a password", color: "bg-slate-200" };
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score += 1;
  if (/\d/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw)) score += 1;

  if (score <= 1) return { score: 1, label: "Weak", color: "bg-rose-500" };
  if (score === 2) return { score: 2, label: "Fair", color: "bg-amber-500" };
  if (score === 3) return { score: 3, label: "Strong", color: "bg-sky-500" };
  return { score: 4, label: "Very Strong", color: "bg-emerald-500" };
}

export default function SecuritySessionsTab({ sessions, onRefresh }: Props) {
  const router = useRouter();
  const { logout } = useAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwLoading, setPwLoading] = useState(false);

  const [sessionBusyId, setSessionBusyId] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(newPassword);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);

    if (newPassword.length < 8) {
      setErrorMsg("New password must be at least 8 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMsg("New password and confirmation do not match.");
      return;
    }

    setPwLoading(true);
    try {
      const res = await apiFetch<{ message: string }>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await onRefresh();
      setSuccessMsg(`${res.message} All other active sessions have been signed out.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update password.");
    } finally {
      setPwLoading(false);
    }
  };

  const handleRevokeSession = async (sessionId: string, isCurrent: boolean) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setSessionBusyId(sessionId);
    try {
      await apiFetch(`/settings/sessions/${sessionId}`, { method: "DELETE" });
      if (isCurrent) {
        await logout();
        router.push("/login");
        return;
      }
      await onRefresh();
      setSuccessMsg("Selected session was revoked.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to revoke session.");
    } finally {
      setSessionBusyId(null);
    }
  };

  const handleRevokeOthers = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setBulkBusy(true);
    try {
      const res = await apiFetch<{ message: string }>("/settings/sessions/revoke-others", {
        method: "POST",
      });
      await onRefresh();
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Unable to revoke other sessions.");
    } finally {
      setBulkBusy(false);
    }
  };

  const handleLogoutAll = async () => {
    setErrorMsg(null);
    setBulkBusy(true);
    try {
      await apiFetch("/settings/sessions/logout-all", { method: "POST" });
      await logout();
      router.push("/login");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Unable to sign out of all sessions.");
      setBulkBusy(false);
    }
  };

  const inputCls =
    "w-full px-3.5 py-2.5 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#123E63]/30 text-[#202B38] dark:text-slate-100";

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

      {/* Password Update */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
              <KeyRound className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Change Password
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Updating your password automatically revokes other active sessions and old tokens.
              </p>
            </div>
          </div>
          <Link
            href="/forgot-password"
            className="text-xs font-semibold text-[#123E63] dark:text-amber-300 hover:underline"
          >
            Account Recovery Options →
          </Link>
        </div>

        <form onSubmit={handlePasswordChange} className="space-y-4 max-w-lg">
          <div>
            <label htmlFor="sec-current-pw" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
              Current Password
            </label>
            <input
              id="sec-current-pw"
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Enter current password"
              className={inputCls}
            />
          </div>

          <div>
            <label htmlFor="sec-new-pw" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
              New Password (minimum 8 characters)
            </label>
            <input
              id="sec-new-pw"
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Choose a strong password"
              className={inputCls}
            />
            {newPassword && (
              <div className="mt-2 space-y-1">
                <div className="grid grid-cols-4 gap-1.5 h-1.5">
                  {[1, 2, 3, 4].map((step) => (
                    <div
                      key={step}
                      className={`rounded-full ${
                        strength.score >= step ? strength.color : "bg-slate-200 dark:bg-slate-700"
                      }`}
                    />
                  ))}
                </div>
                <p className="text-[11px] text-[#64748B] dark:text-slate-400">
                  Password Strength: <strong>{strength.label}</strong>
                </p>
              </div>
            )}
          </div>

          <div>
            <label htmlFor="sec-confirm-pw" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
              Confirm New Password
            </label>
            <input
              id="sec-confirm-pw"
              type="password"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter new password"
              className={inputCls}
            />
          </div>

          <button
            type="submit"
            disabled={pwLoading}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-sm font-semibold disabled:opacity-60 transition"
          >
            <ShieldCheck className="w-4 h-4" />
            <span>{pwLoading ? "Updating Password..." : "Update Password"}</span>
          </button>
        </form>
      </div>

      {/* Server-Backed Active Sessions & Revocation */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
              <Laptop className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Active Sessions ({sessions.length})
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Sessions are tracked in PostgreSQL by session token ID (JTI) and token version.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={bulkBusy || sessions.filter((s) => !s.is_current).length === 0}
              onClick={handleRevokeOthers}
              className="px-3.5 py-2 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] text-xs font-semibold text-[#202B38] dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-[#172A42] disabled:opacity-50"
            >
              Sign Out Other Sessions
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={handleLogoutAll}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold disabled:opacity-60"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Log Out All Sessions</span>
            </button>
          </div>
        </div>

        {sessions.length === 0 ? (
          <div className="p-4 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] text-xs text-[#64748B] dark:text-slate-400 flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#F5A623]" />
            <span>No server session records found for this token. Sign in again to bind a tracked session.</span>
          </div>
        ) : (
          <div className="space-y-2.5">
            {sessions.map((sess) => (
              <div
                key={sess.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-bold text-[#202B38] dark:text-slate-100">
                      {sess.device_label}
                    </p>
                    {sess.is_current && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                        Current Session
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[#64748B] dark:text-slate-400">
                    {sess.ip_address ? `IP ${sess.ip_address} • ` : ""}
                    Last active: {new Date(sess.last_active_at).toLocaleString()} • Expires:{" "}
                    {new Date(sess.expires_at).toLocaleDateString()}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={sessionBusyId === sess.id}
                  onClick={() => handleRevokeSession(sess.id, sess.is_current)}
                  className="px-3.5 py-1.5 rounded-xl border border-rose-200 dark:border-rose-800/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20 text-xs font-semibold shrink-0"
                >
                  {sessionBusyId === sess.id
                    ? "Revoking..."
                    : sess.is_current
                    ? "Sign Out Here"
                    : "Revoke"}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
