"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import {
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  GraduationCap,
  MapPin,
  Save,
  Shield,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import type { ProfileCompletion, ProfilePrivacySummary, StudentProfile } from "@/types/profile";
import { resolveAvatarFullUrl } from "@/context/AuthContext";

interface ProfileHeaderCardProps {
  profile: StudentProfile;
  completion: ProfileCompletion;
  privacy: ProfilePrivacySummary;
  isDirty: boolean;
  isSaving: boolean;
  isUploadingAvatar: boolean;
  onSave: () => void;
  onUploadAvatar: (file: File) => void;
  onDeleteAvatar: () => void;
  onOpenPublicPreview: () => void;
}

export default function ProfileHeaderCard({
  profile,
  completion,
  privacy,
  isDirty,
  isSaving,
  isUploadingAvatar,
  onSave,
  onUploadAvatar,
  onDeleteAvatar,
  onOpenPublicPreview,
}: ProfileHeaderCardProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [showBreakdown, setShowBreakdown] = useState(false);

  const avatarSrc = resolveAvatarFullUrl(profile.avatar_url);
  const locationParts = [profile.city_location, profile.state, profile.country].filter(Boolean);
  const locationLabel = locationParts.join(", ");

  const visibilityLabel =
    privacy.profile_visibility === "public"
      ? "Public Profile"
      : privacy.profile_visibility === "students_only"
      ? "Students Only"
      : "Private Profile";

  return (
    <section className="rounded-2xl bg-gradient-to-br from-[#0D3557] via-[#123E63] to-[#1A4B75] text-white p-5 sm:p-7 shadow-lg border border-[#1E5685]/60">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="flex flex-col sm:flex-row sm:items-center gap-5 min-w-0">
          {/* Avatar + Upload/Delete Controls */}
          <div className="flex items-center gap-4 shrink-0">
            <div className="relative w-20 h-20 sm:w-24 sm:h-24 rounded-2xl bg-white/10 border-2 border-white/25 flex items-center justify-center overflow-hidden shadow-md">
              {avatarSrc ? (
                <img
                  src={avatarSrc}
                  alt={profile.full_name || "Student avatar"}
                  className="w-full h-full object-cover"
                />
              ) : (
                <UserIcon className="w-10 h-10 text-white/80" />
              )}
            </div>
            <div className="flex flex-col gap-2 sm:hidden">
              <button
                type="button"
                disabled={isUploadingAvatar}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-semibold transition"
              >
                <Camera className="w-3.5 h-3.5" />
                <span>{isUploadingAvatar ? "Uploading..." : "Change Photo"}</span>
              </button>
              {profile.avatar_url && (
                <button
                  type="button"
                  disabled={isUploadingAvatar}
                  onClick={onDeleteAvatar}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 text-rose-100 text-xs font-semibold transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Remove</span>
                </button>
              )}
            </div>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            aria-label="Upload profile photograph"
            onChange={(e) => {
              const selected = e.target.files?.[0];
              if (selected) {
                onUploadAvatar(selected);
              }
              e.target.value = "";
            }}
          />

          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl sm:text-2xl font-bold tracking-tight truncate">
                {profile.full_name || "Student Profile"}
              </h2>
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-white/15 border border-white/20 text-[#BCD3E6]">
                <Shield className="w-3 h-3 text-[#F5A623]" />
                {visibilityLabel}
              </span>
            </div>

            <p className="text-sm text-[#D6E6F4] line-clamp-2">
              {profile.headline ||
                profile.target_role ||
                "Add a professional headline and career target to stand out."}
            </p>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#A8C6DF] pt-0.5">
              {(profile.college_name || profile.degree) && (
                <span className="inline-flex items-center gap-1.5">
                  <GraduationCap className="w-3.5 h-3.5 text-[#F5A623]" />
                  {[profile.degree, profile.branch || profile.department, profile.college_name]
                    .filter(Boolean)
                    .join(" • ")}
                </span>
              )}
              {locationLabel && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-[#F5A623]" />
                  {locationLabel}
                </span>
              )}
            </div>

            <div className="hidden sm:flex flex-wrap items-center gap-2 pt-2">
              <button
                type="button"
                disabled={isUploadingAvatar}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-semibold transition"
              >
                <Camera className="w-3.5 h-3.5" />
                <span>{isUploadingAvatar ? "Uploading..." : "Upload Photo"}</span>
              </button>
              {profile.avatar_url && (
                <button
                  type="button"
                  disabled={isUploadingAvatar}
                  onClick={onDeleteAvatar}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 text-rose-100 text-xs font-semibold transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Remove Photo</span>
                </button>
              )}
              <button
                type="button"
                onClick={onOpenPublicPreview}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold transition"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Preview Public View</span>
              </button>
              <Link
                href="/settings?tab=privacy"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold transition"
              >
                <Shield className="w-3.5 h-3.5" />
                <span>Privacy Settings</span>
              </Link>
            </div>
          </div>
        </div>

        {/* Completion Gauge & Primary Save CTA */}
        <div className="flex flex-col sm:flex-row lg:flex-col items-stretch sm:items-center lg:items-end justify-between gap-4 shrink-0 bg-white/10 border border-white/15 rounded-2xl p-4 min-w-[230px]">
          <div className="w-full space-y-2">
            <div className="flex items-center justify-between text-xs font-semibold">
              <span className="text-[#D6E6F4]">Profile Completion</span>
              <span className="text-[#F5A623] text-sm font-bold">{completion.percentage}%</span>
            </div>
            <div className="w-full h-2.5 rounded-full bg-white/15 overflow-hidden">
              <div
                className="h-full rounded-full bg-[#F5A623] transition-all duration-300"
                style={{ width: `${completion.percentage}%` }}
              />
            </div>
            <button
              type="button"
              onClick={() => setShowBreakdown((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] text-[#BCD3E6] hover:text-white font-medium"
            >
              <span>
                {completion.completed_sections.length} of {completion.sections.length} sections completed
              </span>
              {showBreakdown ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>

          <button
            type="button"
            onClick={onSave}
            disabled={isSaving}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-[#0D3557] font-bold text-sm shadow-md disabled:opacity-60 transition whitespace-nowrap"
          >
            <Save className="w-4 h-4" />
            <span>{isSaving ? "Saving..." : isDirty ? "Save Profile Changes" : "Save Profile"}</span>
          </button>
        </div>
      </div>

      {showBreakdown && (
        <div className="mt-5 pt-4 border-t border-white/15 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {completion.sections.map((section) => (
            <div
              key={section.key}
              className="rounded-xl bg-white/10 border border-white/15 p-3 text-xs space-y-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-white truncate">{section.label}</span>
                <span
                  className={`font-bold shrink-0 ${
                    section.completed ? "text-emerald-300" : "text-[#F5A623]"
                  }`}
                >
                  {section.points_earned}/{section.points_possible}
                </span>
              </div>
              {section.completed ? (
                <p className="text-emerald-200 flex items-center gap-1 text-[11px]">
                  <CheckCircle2 className="w-3 h-3 shrink-0" />
                  <span>Complete</span>
                </p>
              ) : (
                <p className="text-[#BCD3E6] text-[11px]">{section.hint}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
