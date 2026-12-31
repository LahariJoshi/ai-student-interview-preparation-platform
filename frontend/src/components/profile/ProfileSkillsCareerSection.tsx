"use client";

import React, { useState } from "react";
import { Briefcase, Code2, Globe, Link as LinkIcon, Plus, Trash2, X } from "lucide-react";
import type { CustomLinkItem, StudentProfile } from "@/types/profile";

interface Props {
  profile: StudentProfile;
  onChange: (patch: Partial<StudentProfile>) => void;
}

export function isValidHttpUrl(url: string): boolean {
  const trimmed = url.trim();
  if (!trimmed) return true;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

interface TagInputProps {
  id: string;
  label: string;
  items: string[];
  placeholder: string;
  onUpdate: (next: string[]) => void;
}

function TagEditor({ id, label, items, placeholder, onUpdate }: TagInputProps) {
  const [draft, setDraft] = useState("");

  const addItem = () => {
    const clean = draft.trim();
    if (!clean) return;
    if (!items.some((s) => s.toLowerCase() === clean.toLowerCase())) {
      onUpdate([...items, clean]);
    }
    setDraft("");
  };

  const removeItem = (idx: number) => {
    const next = [...items];
    next.splice(idx, 1);
    onUpdate(next);
  };

  return (
    <div className="space-y-2">
      <label htmlFor={id} className="block text-xs font-semibold text-[#202B38] dark:text-slate-200">
        {label}
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addItem();
            }
          }}
          placeholder={placeholder}
          className="flex-1 min-w-0 px-3.5 py-2 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#123E63]/30 text-[#202B38] dark:text-slate-100"
        />
        <button
          type="button"
          onClick={addItem}
          className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1 shrink-0"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Add</span>
        </button>
      </div>
      {items.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {items.map((item, idx) => (
            <span
              key={`${item}-${idx}`}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-slate-100 border border-[#123E63]/15 dark:border-[#2C5282]"
            >
              <span>{item}</span>
              <button
                type="button"
                aria-label={`Remove ${item}`}
                onClick={() => removeItem(idx)}
                className="text-slate-500 hover:text-rose-500 transition"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ProfileSkillsCareerSection({ profile, onChange }: Props) {
  const [newLink, setNewLink] = useState<CustomLinkItem>({ label: "", url: "" });
  const [linkError, setLinkError] = useState<string | null>(null);

  const addCustomLink = () => {
    setLinkError(null);
    if (!newLink.label.trim() || !newLink.url.trim()) {
      setLinkError("Provide both a label and URL.");
      return;
    }
    if (!isValidHttpUrl(newLink.url)) {
      setLinkError("Custom links must begin with http:// or https://.");
      return;
    }
    onChange({
      other_links: [
        ...(profile.other_links || []),
        { label: newLink.label.trim(), url: newLink.url.trim() },
      ],
    });
    setNewLink({ label: "", url: "" });
  };

  const removeCustomLink = (idx: number) => {
    const next = [...(profile.other_links || [])];
    next.splice(idx, 1);
    onChange({ other_links: next });
  };

  const inputCls =
    "w-full px-3.5 py-2.5 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#123E63]/30 text-[#202B38] dark:text-slate-100";
  const labelCls =
    "block text-xs font-semibold text-[#202B38] dark:text-slate-200 mb-1.5";

  return (
    <div className="space-y-6">
      {/* Technical Skills & Stack */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
            <Code2 className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Skills, Languages & Technologies
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Add skills individually so ATS and recommendation engines understand your stack.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <TagEditor
            id="skills-languages"
            label="Programming Languages"
            items={profile.programming_languages || []}
            placeholder="e.g. Python, TypeScript, Java"
            onUpdate={(next) => onChange({ programming_languages: next })}
          />
          <TagEditor
            id="skills-frameworks"
            label="Frameworks & Libraries"
            items={profile.frameworks || []}
            placeholder="e.g. React, Next.js, FastAPI"
            onUpdate={(next) => onChange({ frameworks: next })}
          />
          <TagEditor
            id="skills-tools"
            label="Tools & Platforms"
            items={profile.tools_technologies || []}
            placeholder="e.g. Docker, PostgreSQL, Git"
            onUpdate={(next) => onChange({ tools_technologies: next })}
          />
          <TagEditor
            id="skills-core"
            label="Core Technical Competencies"
            items={profile.tech_skills || []}
            placeholder="e.g. Data Structures, System Design, REST APIs"
            onUpdate={(next) => onChange({ tech_skills: next })}
          />
        </div>
      </div>

      {/* Career Targeting */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
            <Briefcase className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Career Interests & Target Roles
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Define your primary role focus, experience level, and dream companies.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="career-target-role" className={labelCls}>
              Primary Target Role
            </label>
            <input
              id="career-target-role"
              type="text"
              value={profile.target_role || ""}
              onChange={(e) => onChange({ target_role: e.target.value })}
              placeholder="e.g. Software Development Engineer (SDE)"
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="career-exp-level" className={labelCls}>
              Experience Level
            </label>
            <select
              id="career-exp-level"
              value={profile.experience_level || ""}
              onChange={(e) => onChange({ experience_level: e.target.value || null })}
              className={inputCls}
            >
              <option value="">Select Level</option>
              <option value="Student / Fresher">Student / Fresher (0 YOE)</option>
              <option value="Entry Level">Entry Level / New Grad (0–1 YOE)</option>
              <option value="Junior Developer">Junior Developer (1–2 YOE)</option>
              <option value="Mid Level">Mid-Level Engineer (2–4 YOE)</option>
            </select>
          </div>
          <TagEditor
            id="career-preferred-roles"
            label="Preferred Job Roles"
            items={profile.preferred_roles || []}
            placeholder="e.g. Backend Engineer, ML Engineer"
            onUpdate={(next) => onChange({ preferred_roles: next })}
          />
          <TagEditor
            id="career-interests"
            label="Career Interests & Domains"
            items={profile.career_interests || []}
            placeholder="e.g. Distributed Systems, Applied AI"
            onUpdate={(next) => onChange({ career_interests: next })}
          />
          <div className="md:col-span-2">
            <TagEditor
              id="career-target-companies"
              label="Target Companies"
              items={profile.target_companies || []}
              placeholder="e.g. Google, Microsoft, Atlassian"
              onUpdate={(next) => onChange({ target_companies: next })}
            />
          </div>
        </div>
      </div>

      {/* Social & Professional Links */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="w-9 h-9 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
            <Globe className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Social & Professional Links
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Only validated http:// or https:// links are accepted for profile safety.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[
            { id: "link-github", key: "github_url" as const, label: "GitHub Profile URL", placeholder: "https://github.com/username" },
            { id: "link-linkedin", key: "linkedin_url" as const, label: "LinkedIn Profile URL", placeholder: "https://linkedin.com/in/username" },
            { id: "link-portfolio", key: "portfolio_url" as const, label: "Portfolio Website URL", placeholder: "https://portfolio.example.com" },
            { id: "link-website", key: "website_url" as const, label: "Personal Website / Blog", placeholder: "https://example.dev" },
          ].map((field) => {
            const val = profile[field.key] || "";
            const invalid = val.trim().length > 0 && !isValidHttpUrl(val);
            return (
              <div key={field.key}>
                <label htmlFor={field.id} className={labelCls}>
                  {field.label}
                </label>
                <input
                  id={field.id}
                  type="url"
                  value={val}
                  onChange={(e) => onChange({ [field.key]: e.target.value })}
                  placeholder={field.placeholder}
                  className={`${inputCls} ${invalid ? "border-rose-500" : ""}`}
                />
                {invalid && (
                  <p className="text-[11px] text-rose-500 mt-1">
                    Enter a valid http:// or https:// URL.
                  </p>
                )}
              </div>
            );
          })}
        </div>

        <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] dark:text-slate-100 flex items-center gap-2">
            <LinkIcon className="w-4 h-4 text-[#123E63] dark:text-amber-300" />
            <span>Additional Professional Links</span>
          </h4>
          {(profile.other_links || []).map((item, idx) => (
            <div
              key={`${item.label}-${idx}`}
              className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
            >
              <div className="min-w-0">
                <p className="text-xs font-bold text-[#202B38] dark:text-slate-100">{item.label}</p>
                <p className="text-xs text-[#123E63] dark:text-amber-300 truncate">{item.url}</p>
              </div>
              <button
                type="button"
                onClick={() => removeCustomLink(idx)}
                aria-label={`Remove ${item.label}`}
                className="p-1.5 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 rounded-lg"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 bg-[#F8FAFC] dark:bg-[#0D1A2B] p-3.5 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B]">
            <input
              type="text"
              placeholder="Label (e.g. LeetCode)"
              value={newLink.label}
              onChange={(e) => setNewLink({ ...newLink, label: e.target.value })}
              className={inputCls}
            />
            <input
              type="url"
              placeholder="https://leetcode.com/u/username"
              value={newLink.url}
              onChange={(e) => setNewLink({ ...newLink, url: e.target.value })}
              className={inputCls}
            />
            <button
              type="button"
              onClick={addCustomLink}
              className="px-4 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center justify-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Link</span>
            </button>
          </div>
          {linkError && <p className="text-xs text-rose-500">{linkError}</p>}
        </div>
      </div>
    </div>
  );
}
