"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BookOpen, GraduationCap, Plus, Trash2, UserCheck } from "lucide-react";
import type {
  AcademicAchievementItem,
  EducationItem,
  StudentProfile,
} from "@/types/profile";

interface Props {
  profile: StudentProfile;
  onChange: (patch: Partial<StudentProfile>) => void;
}

export default function ProfilePersonalAcademicForm({ profile, onChange }: Props) {
  const [newEdu, setNewEdu] = useState<EducationItem>({
    institution: "",
    degree: "",
    field_of_study: "",
    start_year: undefined,
    end_year: undefined,
    grade: "",
    description: "",
  });

  const [newAcadAch, setNewAcadAch] = useState<AcademicAchievementItem>({
    title: "",
    issuer: "",
    year: "",
    description: "",
  });

  const addEducation = () => {
    if (!newEdu.institution.trim() || !newEdu.degree.trim()) return;
    const next: EducationItem = {
      ...newEdu,
      id: `${Date.now()}`,
      institution: newEdu.institution.trim(),
      degree: newEdu.degree.trim(),
      field_of_study: newEdu.field_of_study?.trim() || null,
      grade: newEdu.grade?.trim() || null,
      description: newEdu.description?.trim() || null,
    };
    onChange({ education_history: [...(profile.education_history || []), next] });
    setNewEdu({
      institution: "",
      degree: "",
      field_of_study: "",
      start_year: undefined,
      end_year: undefined,
      grade: "",
      description: "",
    });
  };

  const removeEducation = (index: number) => {
    const next = [...(profile.education_history || [])];
    next.splice(index, 1);
    onChange({ education_history: next });
  };

  const addAcademicAchievement = () => {
    if (!newAcadAch.title.trim()) return;
    const next: AcademicAchievementItem = {
      ...newAcadAch,
      id: `${Date.now()}`,
      title: newAcadAch.title.trim(),
      issuer: newAcadAch.issuer?.trim() || null,
      year: newAcadAch.year?.trim() || null,
      description: newAcadAch.description?.trim() || null,
    };
    onChange({ academic_achievements: [...(profile.academic_achievements || []), next] });
    setNewAcadAch({ title: "", issuer: "", year: "", description: "" });
  };

  const removeAcademicAchievement = (index: number) => {
    const next = [...(profile.academic_achievements || [])];
    next.splice(index, 1);
    onChange({ academic_achievements: next });
  };

  const inputCls =
    "w-full px-3.5 py-2.5 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#123E63]/30 text-[#202B38] dark:text-slate-100";
  const labelCls =
    "block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5";

  return (
    <div className="space-y-6">
      {/* Personal Information */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center justify-between gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
              <UserCheck className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Personal Information
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Keep your identity, contact details, and short bio up to date.
              </p>
            </div>
          </div>
          <Link
            href="/settings?tab=account"
            className="text-xs font-semibold text-[#123E63] dark:text-amber-300 hover:underline shrink-0"
          >
            Change Verified Email →
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="profile-full-name" className={labelCls}>
              Full Name
            </label>
            <input
              id="profile-full-name"
              type="text"
              value={profile.full_name || ""}
              onChange={(e) => onChange({ full_name: e.target.value })}
              placeholder="e.g. Aarav Sharma"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-email-readonly" className={labelCls}>
              Email Address (Verified via Account Settings)
            </label>
            <input
              id="profile-email-readonly"
              type="email"
              value={profile.email || ""}
              disabled
              className={`${inputCls} opacity-75 cursor-not-allowed bg-slate-50 dark:bg-[#091320]`}
            />
          </div>
          <div>
            <label htmlFor="profile-phone" className={labelCls}>
              Phone Number
            </label>
            <input
              id="profile-phone"
              type="tel"
              value={profile.phone_number || ""}
              onChange={(e) => onChange({ phone_number: e.target.value })}
              placeholder="+91 98765 43210"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-dob" className={labelCls}>
              Date of Birth
            </label>
            <input
              id="profile-dob"
              type="date"
              value={profile.date_of_birth || ""}
              onChange={(e) => onChange({ date_of_birth: e.target.value || null })}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-gender" className={labelCls}>
              Gender (Optional)
            </label>
            <select
              id="profile-gender"
              value={profile.gender || ""}
              onChange={(e) => onChange({ gender: e.target.value || null })}
              className={inputCls}
            >
              <option value="">Prefer not to say</option>
              <option value="Female">Female</option>
              <option value="Male">Male</option>
              <option value="Non-binary">Non-binary</option>
              <option value="Other">Other</option>
            </select>
          </div>
          <div>
            <label htmlFor="profile-location" className={labelCls}>
              City / Location
            </label>
            <input
              id="profile-location"
              type="text"
              value={profile.city_location || ""}
              onChange={(e) => onChange({ city_location: e.target.value })}
              placeholder="e.g. Bengaluru"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-state" className={labelCls}>
              State / Region
            </label>
            <input
              id="profile-state"
              type="text"
              value={profile.state || ""}
              onChange={(e) => onChange({ state: e.target.value })}
              placeholder="e.g. Karnataka"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-country" className={labelCls}>
              Country
            </label>
            <input
              id="profile-country"
              type="text"
              value={profile.country || ""}
              onChange={(e) => onChange({ country: e.target.value })}
              placeholder="e.g. India"
              className={inputCls}
            />
          </div>
          <div className="md:col-span-2">
            <label htmlFor="profile-headline" className={labelCls}>
              Professional Headline
            </label>
            <input
              id="profile-headline"
              type="text"
              maxLength={180}
              value={profile.headline || ""}
              onChange={(e) => onChange({ headline: e.target.value })}
              placeholder="e.g. Final-year CSE Undergraduate | Full-Stack Developer & Problem Solver"
              className={inputCls}
            />
          </div>
          <div className="md:col-span-2">
            <label htmlFor="profile-bio" className={labelCls}>
              Short Biography
            </label>
            <textarea
              id="profile-bio"
              rows={3}
              maxLength={2000}
              value={profile.bio || ""}
              onChange={(e) => onChange({ bio: e.target.value })}
              placeholder="Share a concise summary of your academic background, engineering strengths, and goals."
              className={inputCls}
            />
          </div>
        </div>
      </div>

      {/* Academic Information */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
            <GraduationCap className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Academic Information
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              College credentials, CGPA/percentage, education timeline, and academic distinctions.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="md:col-span-2">
            <label htmlFor="profile-college" className={labelCls}>
              College / University Name
            </label>
            <input
              id="profile-college"
              type="text"
              value={profile.college_name || ""}
              onChange={(e) => onChange({ college_name: e.target.value })}
              placeholder="e.g. National Institute of Technology"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-degree" className={labelCls}>
              Degree
            </label>
            <input
              id="profile-degree"
              type="text"
              value={profile.degree || ""}
              onChange={(e) => onChange({ degree: e.target.value })}
              placeholder="e.g. B.Tech / B.E. / MCA"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-department" className={labelCls}>
              Department
            </label>
            <input
              id="profile-department"
              type="text"
              value={profile.department || ""}
              onChange={(e) => onChange({ department: e.target.value })}
              placeholder="e.g. Computer Science & Engineering"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-branch" className={labelCls}>
              Branch / Specialization
            </label>
            <input
              id="profile-branch"
              type="text"
              value={profile.branch || ""}
              onChange={(e) => onChange({ branch: e.target.value })}
              placeholder="e.g. AI & Data Science"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-current-year" className={labelCls}>
              Current Academic Year
            </label>
            <select
              id="profile-current-year"
              value={profile.current_year || ""}
              onChange={(e) => onChange({ current_year: e.target.value || null })}
              className={inputCls}
            >
              <option value="">Select Year</option>
              <option value="1st Year">1st Year</option>
              <option value="2nd Year">2nd Year</option>
              <option value="3rd Year">3rd Year</option>
              <option value="Final Year">Final Year</option>
              <option value="Graduate">Graduate / Alumni</option>
            </select>
          </div>
          <div>
            <label htmlFor="profile-grad-year" className={labelCls}>
              Graduation Year
            </label>
            <input
              id="profile-grad-year"
              type="number"
              min={1990}
              max={2040}
              value={profile.graduation_year ?? ""}
              onChange={(e) =>
                onChange({
                  graduation_year: e.target.value ? Number(e.target.value) : null,
                })
              }
              placeholder="2026"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="profile-grade-scale" className={labelCls}>
              Grade Scale
            </label>
            <select
              id="profile-grade-scale"
              value={profile.grade_scale || "cgpa_10"}
              onChange={(e) =>
                onChange({
                  grade_scale: e.target.value as "cgpa_10" | "cgpa_4" | "percentage",
                })
              }
              className={inputCls}
            >
              <option value="cgpa_10">CGPA (Out of 10)</option>
              <option value="cgpa_4">GPA (Out of 4)</option>
              <option value="percentage">Percentage (%)</option>
            </select>
          </div>
          <div>
            <label htmlFor="profile-cgpa" className={labelCls}>
              Current CGPA / Percentage
            </label>
            <input
              id="profile-cgpa"
              type="number"
              step="0.01"
              min={0}
              max={
                profile.grade_scale === "cgpa_4"
                  ? 4
                  : profile.grade_scale === "percentage"
                  ? 100
                  : 10
              }
              value={profile.cgpa ?? ""}
              onChange={(e) =>
                onChange({
                  cgpa: e.target.value === "" ? null : Number(e.target.value),
                })
              }
              placeholder={profile.grade_scale === "percentage" ? "86.5" : "8.9"}
              className={inputCls}
            />
          </div>
        </div>

        {/* Education History List */}
        <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] dark:text-slate-100 flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-[#123E63] dark:text-amber-300" />
            <span>Education History</span>
          </h4>
          {(profile.education_history || []).length > 0 && (
            <div className="space-y-2">
              {(profile.education_history || []).map((item, idx) => (
                <div
                  key={item.id || `${item.institution}-${idx}`}
                  className="flex items-start justify-between gap-3 p-3.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">
                      {item.degree}
                      {item.field_of_study ? ` — ${item.field_of_study}` : ""}
                    </p>
                    <p className="text-xs text-[#64748B] dark:text-slate-400">
                      {item.institution}
                      {(item.start_year || item.end_year) &&
                        ` • ${item.start_year || "?"} – ${item.end_year || "Present"}`}
                      {item.grade ? ` • Grade: ${item.grade}` : ""}
                    </p>
                    {item.description && (
                      <p className="text-xs text-[#64748B] dark:text-slate-400 mt-1">
                        {item.description}
                      </p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => removeEducation(idx)}
                    aria-label={`Remove ${item.institution}`}
                    className="p-1.5 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 rounded-lg transition shrink-0"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 bg-[#F8FAFC] dark:bg-[#0D1A2B] p-3.5 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B]">
            <input
              type="text"
              placeholder="Institution name"
              value={newEdu.institution}
              onChange={(e) => setNewEdu({ ...newEdu, institution: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Degree / Board (e.g. 12th CBSE)"
              value={newEdu.degree}
              onChange={(e) => setNewEdu({ ...newEdu, degree: e.target.value })}
              className={inputCls}
            />
            <input
              type="number"
              placeholder="End year (e.g. 2022)"
              value={newEdu.end_year ?? ""}
              onChange={(e) =>
                setNewEdu({
                  ...newEdu,
                  end_year: e.target.value ? Number(e.target.value) : undefined,
                })
              }
              className={inputCls}
            />
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Score / GPA"
                value={newEdu.grade || ""}
                onChange={(e) => setNewEdu({ ...newEdu, grade: e.target.value })}
                className={inputCls}
              />
              <button
                type="button"
                onClick={addEducation}
                className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1 shrink-0"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add</span>
              </button>
            </div>
          </div>
        </div>

        {/* Academic Achievements */}
        <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] dark:text-slate-100">
            Academic Honors & Scholarships
          </h4>
          {(profile.academic_achievements || []).length > 0 && (
            <div className="space-y-2">
              {(profile.academic_achievements || []).map((item, idx) => (
                <div
                  key={item.id || `${item.title}-${idx}`}
                  className="flex items-start justify-between gap-3 p-3 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">
                      {item.title}
                    </p>
                    <p className="text-xs text-[#64748B] dark:text-slate-400">
                      {[item.issuer, item.year].filter(Boolean).join(" • ")}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeAcademicAchievement(idx)}
                    aria-label={`Remove ${item.title}`}
                    className="p-1.5 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 rounded-lg transition shrink-0"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 bg-[#F8FAFC] dark:bg-[#0D1A2B] p-3.5 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B]">
            <input
              type="text"
              placeholder="Honor / Scholarship title"
              value={newAcadAch.title}
              onChange={(e) => setNewAcadAch({ ...newAcadAch, title: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Issuer (e.g. Dean's List)"
              value={newAcadAch.issuer || ""}
              onChange={(e) => setNewAcadAch({ ...newAcadAch, issuer: e.target.value })}
              className={inputCls}
            />
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Year"
                value={newAcadAch.year || ""}
                onChange={(e) => setNewAcadAch({ ...newAcadAch, year: e.target.value })}
                className={inputCls}
              />
              <button
                type="button"
                onClick={addAcademicAchievement}
                className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1 shrink-0"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
