"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Mail, Save, User as UserIcon } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import type { AccountSettingsInfo } from "@/types/settings";

interface Props {
  account: AccountSettingsInfo;
  smtpConfigured: boolean;
  devRecoveryAvailable: boolean;
  initialVerifyToken?: string | null;
  onRefresh: () => Promise<void>;
}

export default function AccountSettingsTab({
  account,
  smtpConfigured,
  devRecoveryAvailable,
  initialVerifyToken,
  onRefresh,
}: Props) {
  const { updateUserLocal } = useAuth();
  const [fullName, setFullName] = useState(account.full_name || "");
  const [savingAccount, setSavingAccount] = useState(false);

  const [newEmail, setNewEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [verifyToken, setVerifyToken] = useState(initialVerifyToken || "");
  const [devKey, setDevKey] = useState("");
  const [emailBusy, setEmailBusy] = useState(false);

  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setFullName(account.full_name || "");
  }, [account.full_name]);

  useEffect(() => {
    if (initialVerifyToken) {
      setVerifyToken(initialVerifyToken);
    }
  }, [initialVerifyToken]);

  const handleSaveName = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    if (fullName.trim().length < 2) {
      setErrorMsg("Full name must be at least 2 characters.");
      return;
    }
    setSavingAccount(true);
    try {
      await apiFetch("/settings/account", {
        method: "PUT",
        body: JSON.stringify({ full_name: fullName.trim() }),
      });
      updateUserLocal({ full_name: fullName.trim() });
      await onRefresh();
      setSuccessMsg("Account name updated successfully.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to update account details.");
    } finally {
      setSavingAccount(false);
    }
  };

  const handleRequestEmailChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setEmailBusy(true);
    try {
      const res = await apiFetch<{ message: string; pending_email?: string }>("/settings/email-change/request", {
        method: "POST",
        body: JSON.stringify({
          new_email: newEmail.trim(),
          current_password: currentPassword,
        }),
      });
      setSuccessMsg(res.message);
      setCurrentPassword("");
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Unable to initiate email change.");
    } finally {
      setEmailBusy(false);
    }
  };

  const handleConfirmEmailToken = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setEmailBusy(true);
    try {
      const res = await apiFetch<{ message: string; email?: string }>("/settings/email-change/confirm", {
        method: "POST",
        body: JSON.stringify({ token: verifyToken.trim() }),
      });
      if (res.email) updateUserLocal({ email: res.email });
      setVerifyToken("");
      await onRefresh();
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Invalid or expired verification token.");
    } finally {
      setEmailBusy(false);
    }
  };

  const handleDevConfirmEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSuccessMsg(null);
    setEmailBusy(true);
    try {
      const res = await apiFetch<{ message: string; email?: string }>("/settings/email-change/dev-confirm", {
        method: "POST",
        body: JSON.stringify({
          new_email: newEmail.trim(),
          current_password: currentPassword,
          dev_recovery_key: devKey.trim(),
        }),
      });
      if (res.email) updateUserLocal({ email: res.email });
      setNewEmail("");
      setCurrentPassword("");
      setDevKey("");
      await onRefresh();
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Unable to update email address.");
    } finally {
      setEmailBusy(false);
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

      {/* Account Summary & Editable Display Name */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
            <UserIcon className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Account Information
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Core identity details, role, and account registration metadata.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <p className="text-[#8993A0] uppercase font-semibold">Account Status</p>
            <p className="text-sm font-bold text-emerald-600 dark:text-emerald-400 mt-1 capitalize">
              {account.account_status}
            </p>
          </div>
          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <p className="text-[#8993A0] uppercase font-semibold">Role</p>
            <p className="text-sm font-bold text-[#202B38] dark:text-slate-100 mt-1 capitalize">
              {account.role}
            </p>
          </div>
          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <p className="text-[#8993A0] uppercase font-semibold">Member Since</p>
            <p className="text-sm font-bold text-[#202B38] dark:text-slate-100 mt-1">
              {new Date(account.created_at).toLocaleDateString()}
            </p>
          </div>
        </div>

        <form onSubmit={handleSaveName} className="grid grid-cols-1 md:grid-cols-2 gap-4 items-end">
          <div>
            <label htmlFor="settings-full-name" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
              Full Name
            </label>
            <input
              id="settings-full-name"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
              minLength={2}
              className={inputCls}
            />
          </div>
          <div>
            <button
              type="submit"
              disabled={savingAccount}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-sm font-semibold disabled:opacity-60 transition"
            >
              <Save className="w-4 h-4" />
              <span>{savingAccount ? "Saving..." : "Update Name"}</span>
            </button>
          </div>
        </form>
      </div>

      {/* Verified Email Update */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
            <Mail className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Email Address & Verification
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Current Email: <strong className="text-[#202B38] dark:text-slate-200">{account.email}</strong>
            </p>
          </div>
        </div>

        {account.pending_email && (
          <div className="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/40 text-xs text-amber-800 dark:text-amber-300">
            Pending email change to <strong>{account.pending_email}</strong> awaiting verification.
          </div>
        )}

        {smtpConfigured ? (
          <div className="space-y-5">
            <form onSubmit={handleRequestEmailChange} className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="settings-new-email" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                  New Email Address
                </label>
                <input
                  id="settings-new-email"
                  type="email"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  required
                  placeholder="new.email@university.edu"
                  className={inputCls}
                />
              </div>
              <div>
                <label htmlFor="settings-email-pw" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                  Current Password
                </label>
                <input
                  id="settings-email-pw"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  required
                  placeholder="Confirm your password"
                  className={inputCls}
                />
              </div>
              <div>
                <button
                  type="submit"
                  disabled={emailBusy}
                  className="px-4 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold"
                >
                  {emailBusy ? "Sending..." : "Send Verification Email"}
                </button>
              </div>
            </form>

            <form onSubmit={handleConfirmEmailToken} className="pt-4 border-t border-[#E5E9EF] dark:border-[#1E324B] flex flex-col sm:flex-row gap-3 items-end">
              <div className="flex-1 w-full">
                <label htmlFor="settings-email-token" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                  Verification Token (from email)
                </label>
                <input
                  id="settings-email-token"
                  type="text"
                  value={verifyToken}
                  onChange={(e) => setVerifyToken(e.target.value)}
                  placeholder="Paste verification token"
                  className={inputCls}
                />
              </div>
              <button
                type="submit"
                disabled={emailBusy || verifyToken.trim().length < 16}
                className="px-4 py-2.5 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-[#0D3557] text-xs font-bold disabled:opacity-50 shrink-0"
              >
                Verify & Update Email
              </button>
            </form>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] text-xs text-[#475569] dark:text-slate-300">
              Outbound SMTP email delivery is not configured on this server. Email updates require password confirmation
              {devRecoveryAvailable
                ? " and your server development authorization key (local development mode)."
                : " once an administrator configures SMTP credentials."}
            </div>
            {devRecoveryAvailable && (
              <form onSubmit={handleDevConfirmEmail} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
                <div>
                  <label htmlFor="dev-new-email" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                    New Email Address
                  </label>
                  <input
                    id="dev-new-email"
                    type="email"
                    required
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    placeholder="student.new@college.edu"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label htmlFor="dev-email-pw" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                    Current Password
                  </label>
                  <input
                    id="dev-email-pw"
                    type="password"
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Current password"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label htmlFor="dev-email-key" className="block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5">
                    Dev Verification Key
                  </label>
                  <input
                    id="dev-email-key"
                    type="password"
                    required
                    value={devKey}
                    onChange={(e) => setDevKey(e.target.value)}
                    placeholder="DEV_RECOVERY_KEY"
                    className={inputCls}
                  />
                </div>
                <div>
                  <button
                    type="submit"
                    disabled={emailBusy}
                    className="px-4 py-2.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold"
                  >
                    {emailBusy ? "Verifying..." : "Verify & Update Email"}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
