"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  Loader2,
  Lock,
  Save,
  X,
} from "lucide-react";
import { apiFetch, apiUpload, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import type { ProfileOverviewResponse, StudentProfile } from "@/types/profile";
import ProfileHeaderCard from "@/components/profile/ProfileHeaderCard";
import ProfilePersonalAcademicForm from "@/components/profile/ProfilePersonalAcademicForm";
import ProfileSkillsCareerSection, { isValidHttpUrl } from "@/components/profile/ProfileSkillsCareerSection";
import ProfilePortfolioSection from "@/components/profile/ProfilePortfolioSection";
import ProfileIntegrationsPanel from "@/components/profile/ProfileIntegrationsPanel";

type ProfileTab = "overview" | "personal" | "skills" | "portfolio";

export default function ProfilePage() {
  const { user, isLoading: authLoading, setAvatarUrl, updateUserLocal } = useAuth();
  const [overview, setOverview] = useState<ProfileOverviewResponse | null>(null);
  const [draft, setDraft] = useState<StudentProfile | null>(null);
  const [activeTab, setActiveTab] = useState<ProfileTab>("overview");
  const [isDirty, setIsDirty] = useState(false);

  const [isFetching, setIsFetching] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isUploadingAvatar, setIsUploadingAvatar] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [publicPreviewOpen, setPublicPreviewOpen] = useState(false);
  const [publicPreviewData, setPublicPreviewData] = useState<any>(null);
  const [publicPreviewLoading, setPublicPreviewLoading] = useState(false);

  const loadOverview = useCallback(async () => {
    setIsFetching(true);
    setErrorMsg(null);
    try {
      const data = await apiFetch<ProfileOverviewResponse>("/profile/overview");
      setOverview(data);
      setDraft(data.profile);
      setIsDirty(false);
      setAvatarUrl(data.profile.avatar_url || null);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to load student profile.");
    } finally {
      setIsFetching(false);
    }
  }, [setAvatarUrl]);

  useEffect(() => {
    if (!authLoading && user) {
      loadOverview();
    } else if (!authLoading && !user) {
      setIsFetching(false);
    }
  }, [authLoading, user, loadOverview]);

  const handlePatch = (patch: Partial<StudentProfile>) => {
    setDraft((prev) => (prev ? { ...prev, ...patch } : prev));
    setIsDirty(true);
    setSuccessMsg(null);
  };

  const handleSaveProfile = async () => {
    if (!draft) return;
    setErrorMsg(null);
    setSuccessMsg(null);

    const urlChecks = [
      { label: "GitHub URL", val: draft.github_url || "" },
      { label: "LinkedIn URL", val: draft.linkedin_url || "" },
      { label: "Portfolio URL", val: draft.portfolio_url || "" },
      { label: "Personal Website URL", val: draft.website_url || "" },
    ];
    for (const item of urlChecks) {
      if (item.val.trim() && !isValidHttpUrl(item.val)) {
        setErrorMsg(`${item.label} must start with http:// or https://.`);
        return;
      }
    }

    setIsSaving(true);
    try {
      const payload = {
        full_name: draft.full_name,
        phone_number: draft.phone_number || null,
        date_of_birth: draft.date_of_birth || null,
        gender: draft.gender || null,
        city_location: draft.city_location || null,
        state: draft.state || null,
        country: draft.country || null,
        headline: draft.headline || null,
        bio: draft.bio || null,
        college_name: draft.college_name || null,
        degree: draft.degree || null,
        department: draft.department || null,
        branch: draft.branch || null,
        current_year: draft.current_year || null,
        graduation_year: draft.graduation_year || null,
        cgpa: draft.cgpa ?? null,
        grade_scale: draft.grade_scale || null,
        education_history: draft.education_history || [],
        academic_achievements: draft.academic_achievements || [],
        target_role: draft.target_role || null,
        experience_level: draft.experience_level || null,
        target_companies: draft.target_companies || [],
        tech_skills: draft.tech_skills || [],
        programming_languages: draft.programming_languages || [],
        frameworks: draft.frameworks || [],
        tools_technologies: draft.tools_technologies || [],
        internships: draft.internships || [],
        work_experience: draft.work_experience || [],
        certifications: draft.certifications || [],
        projects: draft.projects || [],
        achievements: draft.achievements || [],
        career_interests: draft.career_interests || [],
        preferred_roles: draft.preferred_roles || [],
        github_url: draft.github_url || null,
        linkedin_url: draft.linkedin_url || null,
        portfolio_url: draft.portfolio_url || null,
        website_url: draft.website_url || null,
        other_links: draft.other_links || [],
      };

      const updated = await apiFetch<StudentProfile>("/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      updateUserLocal({ full_name: updated.full_name });
      await loadOverview();
      setSuccessMsg("Your student profile has been saved and synchronized.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save profile changes.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleUploadAvatar = async (file: File) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsUploadingAvatar(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiUpload<{ avatar_url: string; message: string }>("/profile/avatar", formData);
      setAvatarUrl(`${res.avatar_url}?t=${Date.now()}`);
      await loadOverview();
      setSuccessMsg(res.message);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to upload photograph.");
    } finally {
      setIsUploadingAvatar(false);
    }
  };

  const handleDeleteAvatar = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setIsUploadingAvatar(true);
    try {
      await apiFetch("/profile/avatar", { method: "DELETE" });
      setAvatarUrl(null);
      await loadOverview();
      setSuccessMsg("Profile photograph removed.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to remove photograph.");
    } finally {
      setIsUploadingAvatar(false);
    }
  };

  const handleOpenPublicPreview = async () => {
    if (!user) return;
    setPublicPreviewOpen(true);
    setPublicPreviewLoading(true);
    try {
      const data = await apiFetch(`/profile/public/${user.id}`);
      setPublicPreviewData(data);
    } catch (err) {
      setPublicPreviewData({ error: err instanceof ApiError ? err.message : "Unable to load preview." });
    } finally {
      setPublicPreviewLoading(false);
    }
  };

  if (authLoading || isFetching) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[420px] gap-3 text-[#64748B] dark:text-slate-400">
        <Loader2 className="w-8 h-8 animate-spin text-[#123E63] dark:text-amber-300" />
        <p className="text-sm font-medium">Loading student profile & module integrations...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="max-w-lg mx-auto custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-8 text-center space-y-4">
        <Lock className="w-10 h-10 mx-auto text-[#123E63] dark:text-amber-300" />
        <h2 className="text-xl font-bold text-[#202B38] dark:text-slate-100">Sign In Required</h2>
        <p className="text-sm text-[#64748B] dark:text-slate-400">
          Sign in to manage your academic details, projects, resume sync, and career profile.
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

  if (!overview || !draft) {
    return (
      <div className="max-w-xl mx-auto custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-6 space-y-3 text-center">
        <AlertCircle className="w-8 h-8 mx-auto text-rose-500" />
        <p className="text-sm font-semibold text-rose-600 dark:text-rose-400">
          {errorMsg || "Unable to load profile overview."}
        </p>
        <button
          type="button"
          onClick={loadOverview}
          className="px-4 py-2 rounded-xl bg-[#123E63] text-white text-xs font-semibold"
        >
          Retry
        </button>
      </div>
    );
  }

  const tabs: { id: ProfileTab; label: string }[] = [
    { id: "overview", label: "Overview & Telemetry" },
    { id: "personal", label: "Personal & Academic" },
    { id: "skills", label: "Skills, Career & Links" },
    { id: "portfolio", label: "Projects, Experience & Awards" },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <ProfileHeaderCard
        profile={draft}
        completion={overview.completion}
        privacy={overview.privacy}
        isDirty={isDirty}
        isSaving={isSaving}
        isUploadingAvatar={isUploadingAvatar}
        onSave={handleSaveProfile}
        onUploadAvatar={handleUploadAvatar}
        onDeleteAvatar={handleDeleteAvatar}
        onOpenPublicPreview={handleOpenPublicPreview}
      />

      {successMsg && (
        <div
          role="status"
          className="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm font-medium flex items-center gap-2"
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm font-medium flex items-center gap-2"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Responsive Tab Strip */}
      <div
        role="tablist"
        aria-label="Profile sections"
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
              className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition ${
                active
                  ? "bg-[#123E63] text-white shadow-sm"
                  : "text-[#64748B] dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-[#172A42]"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeTab === "overview" && (
        <ProfileIntegrationsPanel
          resumeSummary={overview.resume_summary}
          performanceSummary={overview.performance_summary}
        />
      )}

      {activeTab === "personal" && (
        <ProfilePersonalAcademicForm profile={draft} onChange={handlePatch} />
      )}

      {activeTab === "skills" && (
        <ProfileSkillsCareerSection profile={draft} onChange={handlePatch} />
      )}

      {activeTab === "portfolio" && (
        <ProfilePortfolioSection profile={draft} onChange={handlePatch} />
      )}

      {isDirty && (
        <div className="sticky bottom-4 z-30 flex items-center justify-between gap-4 p-4 rounded-2xl bg-[#0D3557] text-white shadow-xl border border-[#1E5685]">
          <p className="text-xs sm:text-sm font-medium">
            You have unsaved profile edits.
          </p>
          <button
            type="button"
            onClick={handleSaveProfile}
            disabled={isSaving}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-[#0D3557] text-xs font-bold shrink-0"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{isSaving ? "Saving..." : "Save Changes"}</span>
          </button>
        </div>
      )}

      {/* Public Profile Preview Modal */}
      {publicPreviewOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#E5E9EF] dark:border-[#1E324B] pb-3">
              <div className="flex items-center gap-2">
                <Eye className="w-5 h-5 text-[#123E63] dark:text-amber-300" />
                <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                  Public & Peer Visibility Preview
                </h3>
              </div>
              <button
                type="button"
                aria-label="Close preview"
                onClick={() => setPublicPreviewOpen(false)}
                className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-[#172A42]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {publicPreviewLoading ? (
              <div className="py-8 flex justify-center">
                <Loader2 className="w-6 h-6 animate-spin text-[#123E63]" />
              </div>
            ) : publicPreviewData?.error ? (
              <p className="text-sm text-rose-500">{publicPreviewData.error}</p>
            ) : (
              <div className="space-y-3 text-xs text-[#475569] dark:text-slate-300">
                <p>
                  Current Visibility Rule:{" "}
                  <span className="font-bold text-[#123E63] dark:text-amber-300 uppercase">
                    {overview.privacy.profile_visibility}
                  </span>
                </p>
                <div className="p-4 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] space-y-1.5">
                  <p className="text-sm font-bold text-[#202B38] dark:text-slate-100">
                    {publicPreviewData?.full_name}
                  </p>
                  <p>{publicPreviewData?.headline || "No headline set"}</p>
                  <p>
                    Personal Info Shown to Others:{" "}
                    <strong>{overview.privacy.show_personal_info ? "Bio & Location Visible" : "Redacted"}</strong>
                  </p>
                  <p>
                    Links Shown to Others:{" "}
                    <strong>{overview.privacy.show_social_links ? "Visible" : "Hidden"}</strong>
                  </p>
                  <p>
                    Performance Stats Shown to Others:{" "}
                    <strong>{overview.privacy.show_performance_stats ? "Visible" : "Hidden"}</strong>
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
