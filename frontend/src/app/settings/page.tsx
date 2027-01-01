"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bell,
  Loader2,
  Lock,
  Palette,
  Settings as SettingsIcon,
  Shield,
  User as UserIcon,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import type { SettingsOverviewResponse } from "@/types/settings";
import AccountSettingsTab from "@/components/settings/AccountSettingsTab";
import SecuritySessionsTab from "@/components/settings/SecuritySessionsTab";
import NotificationsTab from "@/components/settings/NotificationsTab";
import AppearanceAccessibilityTab from "@/components/settings/AppearanceAccessibilityTab";
import PrivacyAccountDataTab from "@/components/settings/PrivacyAccountDataTab";

type SettingsTab = "account" | "security" | "notifications" | "appearance" | "privacy";

export default function SettingsPage() {
  const { user, isLoading: authLoading } = useAuth();
  const [overview, setOverview] = useState<SettingsOverviewResponse | null>(null);
  const [activeTab, setActiveTab] = useState<SettingsTab>("account");
  const [verifyEmailToken, setVerifyEmailToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const tabParam = params.get("tab") as SettingsTab | null;
    if (tabParam && ["account", "security", "notifications", "appearance", "privacy"].includes(tabParam)) {
      setActiveTab(tabParam);
    }
    const tokenParam = params.get("verify_email");
    if (tokenParam) {
      setVerifyEmailToken(tokenParam);
      setActiveTab("account");
    }
  }, []);

  const loadSettings = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    setErrorMsg(null);
    try {
      const data = await apiFetch<SettingsOverviewResponse>("/settings");
      setOverview(data);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to load account settings.");
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  const refreshSettings = useCallback(() => loadSettings(true), [loadSettings]);

  useEffect(() => {
    if (!authLoading && user) {
      loadSettings();
    } else if (!authLoading && !user) {
      setLoading(false);
    }
  }, [authLoading, user, loadSettings]);

  if (authLoading || (loading && !overview)) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[420px] gap-3 text-[#64748B] dark:text-slate-400">
        <Loader2 className="w-8 h-8 animate-spin text-[#123E63] dark:text-amber-300" />
        <p className="text-sm font-medium">Loading account, security, and privacy settings...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="max-w-lg mx-auto custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-8 text-center space-y-4">
        <Lock className="w-10 h-10 mx-auto text-[#123E63] dark:text-amber-300" />
        <h2 className="text-xl font-bold text-[#202B38] dark:text-slate-100">Sign In Required</h2>
        <p className="text-sm text-[#64748B] dark:text-slate-400">
          Sign in to configure account security, active sessions, notifications, theme, and privacy controls.
        </p>
        <Link
          href="/login"
          className="inline-flex px-5 py-2.5 rounded-xl bg-[#123E63] text-white text-sm font-semibold hover:bg-[#0D3557]"
        >
          Go to Sign In
        </Link>
      </div>
    );
  }

  if (!overview) {
    return (
      <div className="max-w-xl mx-auto custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-6 space-y-3 text-center">
        <AlertCircle className="w-8 h-8 mx-auto text-rose-500" />
        <p className="text-sm font-semibold text-rose-600 dark:text-rose-400">
          {errorMsg || "Unable to load settings."}
        </p>
        <button
          type="button"
          onClick={() => loadSettings(false)}
          className="px-4 py-2 rounded-xl bg-[#123E63] text-white text-xs font-semibold"
        >
          Retry
        </button>
      </div>
    );
  }

  const tabs: { id: SettingsTab; label: string; icon: React.ReactNode }[] = [
    { id: "account", label: "Account", icon: <UserIcon className="w-4 h-4" /> },
    { id: "security", label: "Security & Sessions", icon: <Shield className="w-4 h-4" /> },
    { id: "notifications", label: "Notifications", icon: <Bell className="w-4 h-4" /> },
    { id: "appearance", label: "Appearance & Accessibility", icon: <Palette className="w-4 h-4" /> },
    { id: "privacy", label: "Privacy & Data", icon: <Lock className="w-4 h-4" /> },
  ];

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-[#123E63] text-white flex items-center justify-center shadow-sm">
            <SettingsIcon className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-2xl font-bold text-[#202B38] dark:text-slate-100 tracking-tight">
              Account Settings
            </h2>
            <p className="text-sm text-[#64748B] dark:text-slate-400">
              Manage security, sessions, appearance, notifications, privacy, and personal data.
            </p>
          </div>
        </div>
        <Link
          href="/profile"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-white dark:bg-[#111F31] text-xs font-semibold text-[#123E63] dark:text-amber-300 hover:bg-slate-50 dark:hover:bg-[#172A42] self-start sm:self-auto"
        >
          <span>View Student Profile →</span>
        </Link>
      </div>

      {/* Tab Strip */}
      <div
        role="tablist"
        aria-label="Settings categories"
        className="flex flex-wrap gap-2 bg-white dark:bg-[#111F31] p-2 rounded-2xl border border-[#E5E9EF] dark:border-[#1E324B]"
      >
        {tabs.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition ${
                active
                  ? "bg-[#123E63] text-white shadow-sm"
                  : "text-[#64748B] dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-[#172A42]"
              }`}
            >
              {tab.icon}
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {activeTab === "account" && (
        <AccountSettingsTab
          account={overview.account}
          smtpConfigured={overview.smtp_configured}
          devRecoveryAvailable={overview.dev_recovery_available}
          initialVerifyToken={verifyEmailToken}
          onRefresh={refreshSettings}
        />
      )}

      {activeTab === "security" && (
        <SecuritySessionsTab sessions={overview.sessions} onRefresh={refreshSettings} />
      )}

      {activeTab === "notifications" && (
        <NotificationsTab
          notifications={overview.notifications}
          deliveryStatus={overview.notification_delivery}
          onRefresh={refreshSettings}
        />
      )}

      {activeTab === "appearance" && (
        <AppearanceAccessibilityTab appearance={overview.appearance} onRefresh={refreshSettings} />
      )}

      {activeTab === "privacy" && (
        <PrivacyAccountDataTab privacy={overview.privacy} onRefresh={refreshSettings} />
      )}
    </div>
  );
}
