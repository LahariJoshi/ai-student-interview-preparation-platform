"use client";

import React, { useState } from "react";
import { Award, Briefcase, ExternalLink, FolderGit2, Plus, Trash2, Trophy } from "lucide-react";
import type {
  AchievementItem,
  CertificationItem,
  ExperienceItem,
  ProjectItem,
  StudentProfile,
} from "@/types/profile";
import { isValidHttpUrl } from "./ProfileSkillsCareerSection";

interface Props {
  profile: StudentProfile;
  onChange: (patch: Partial<StudentProfile>) => void;
}

export default function ProfilePortfolioSection({ profile, onChange }: Props) {
  const [projDraft, setProjDraft] = useState({
    title: "",
    role: "",
    stackText: "",
    summary: "",
    project_url: "",
    repo_url: "",
  });
  const [projError, setProjError] = useState<string | null>(null);

  const [expKind, setExpKind] = useState<"internships" | "work_experience">("internships");
  const [expDraft, setExpDraft] = useState<ExperienceItem>({
    role: "",
    company: "",
    location: "",
    start_date: "",
    end_date: "",
    current: false,
    description: "",
  });

  const [certDraft, setCertDraft] = useState<CertificationItem>({
    name: "",
    issuer: "",
    issue_date: "",
    credential_url: "",
  });
  const [certError, setCertError] = useState<string | null>(null);

  const [achDraft, setAchDraft] = useState<AchievementItem>({
    title: "",
    category: "",
    date: "",
    description: "",
  });

  const inputCls =
    "w-full px-3.5 py-2.5 text-sm bg-white dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#123E63]/30 text-[#202B38] dark:text-slate-100";

  const addProject = () => {
    setProjError(null);
    if (!projDraft.title.trim()) {
      setProjError("Project title is required.");
      return;
    }
    if (!isValidHttpUrl(projDraft.project_url) || !isValidHttpUrl(projDraft.repo_url)) {
      setProjError("Project and repository URLs must begin with http:// or https://.");
      return;
    }
    const next: ProjectItem = {
      id: `${Date.now()}`,
      title: projDraft.title.trim(),
      role: projDraft.role.trim() || null,
      tech_stack: projDraft.stackText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      summary: projDraft.summary.trim() || null,
      project_url: projDraft.project_url.trim() || null,
      repo_url: projDraft.repo_url.trim() || null,
    };
    onChange({ projects: [...(profile.projects || []), next] });
    setProjDraft({ title: "", role: "", stackText: "", summary: "", project_url: "", repo_url: "" });
  };

  const addExperience = () => {
    if (!expDraft.role.trim() || !expDraft.company.trim()) return;
    const item: ExperienceItem = {
      ...expDraft,
      id: `${Date.now()}`,
      role: expDraft.role.trim(),
      company: expDraft.company.trim(),
      employment_type: expKind === "internships" ? "Internship" : "Full-time / Part-time",
      location: expDraft.location?.trim() || null,
      start_date: expDraft.start_date?.trim() || null,
      end_date: expDraft.current ? "Present" : expDraft.end_date?.trim() || null,
      description: expDraft.description?.trim() || null,
    };
    if (expKind === "internships") {
      onChange({ internships: [...(profile.internships || []), item] });
    } else {
      onChange({ work_experience: [...(profile.work_experience || []), item] });
    }
    setExpDraft({
      role: "",
      company: "",
      location: "",
      start_date: "",
      end_date: "",
      current: false,
      description: "",
    });
  };

  const addCertification = () => {
    setCertError(null);
    if (!certDraft.name.trim()) {
      setCertError("Certification name is required.");
      return;
    }
    if (certDraft.credential_url && !isValidHttpUrl(certDraft.credential_url)) {
      setCertError("Credential URL must begin with http:// or https://.");
      return;
    }
    onChange({
      certifications: [
        ...(profile.certifications || []),
        {
          id: `${Date.now()}`,
          name: certDraft.name.trim(),
          issuer: certDraft.issuer?.trim() || null,
          issue_date: certDraft.issue_date?.trim() || null,
          credential_url: certDraft.credential_url?.trim() || null,
        },
      ],
    });
    setCertDraft({ name: "", issuer: "", issue_date: "", credential_url: "" });
  };

  const addAchievement = () => {
    if (!achDraft.title.trim()) return;
    onChange({
      achievements: [
        ...(profile.achievements || []),
        {
          id: `${Date.now()}`,
          title: achDraft.title.trim(),
          category: achDraft.category?.trim() || null,
          date: achDraft.date?.trim() || null,
          description: achDraft.description?.trim() || null,
        },
      ],
    });
    setAchDraft({ title: "", category: "", date: "", description: "" });
  };

  return (
    <div className="space-y-6">
      {/* Projects */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-3.5">
          <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
            <FolderGit2 className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">Projects</h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Showcase capstone builds, engineering architecture, and deployed links.
            </p>
          </div>
        </div>

        {(profile.projects || []).length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {(profile.projects || []).map((proj, idx) => (
              <div
                key={proj.id || `${proj.title}-${idx}`}
                className="p-4 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B] space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h4 className="text-sm font-bold text-[#202B38] dark:text-slate-100 truncate">
                      {proj.title}
                    </h4>
                    {proj.role && (
                      <p className="text-xs text-[#64748B] dark:text-slate-400">{proj.role}</p>
                    )}
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove project ${proj.title}`}
                    onClick={() => {
                      const next = [...(profile.projects || [])];
                      next.splice(idx, 1);
                      onChange({ projects: next });
                    }}
                    className="p-1.5 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 rounded-lg shrink-0"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                {proj.summary && (
                  <p className="text-xs text-[#475569] dark:text-slate-300 leading-relaxed">
                    {proj.summary}
                  </p>
                )}
                {proj.tech_stack?.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {proj.tech_stack.map((tech, tIdx) => (
                      <span
                        key={`${tech}-${tIdx}`}
                        className="px-2 py-0.5 rounded-full text-[11px] bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] text-[#123E63] dark:text-slate-200"
                      >
                        {tech}
                      </span>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap gap-3 text-xs pt-1">
                  {proj.repo_url && (
                    <a
                      href={proj.repo_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[#123E63] dark:text-amber-300 hover:underline font-medium"
                    >
                      <span>Repository</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                  {proj.project_url && (
                    <a
                      href={proj.project_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[#123E63] dark:text-amber-300 hover:underline font-medium"
                    >
                      <span>Live Demo</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="p-4 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B] space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              placeholder="Project title *"
              value={projDraft.title}
              onChange={(e) => setProjDraft({ ...projDraft, title: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Your role (e.g. Lead Backend)"
              value={projDraft.role}
              onChange={(e) => setProjDraft({ ...projDraft, role: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Tech stack (comma-separated, e.g. FastAPI, React)"
              value={projDraft.stackText}
              onChange={(e) => setProjDraft({ ...projDraft, stackText: e.target.value })}
              className={inputCls}
            />
            <input
              type="url"
              placeholder="GitHub / Repo URL (https://...)"
              value={projDraft.repo_url}
              onChange={(e) => setProjDraft({ ...projDraft, repo_url: e.target.value })}
              className={inputCls}
            />
            <input
              type="url"
              placeholder="Live Project URL (https://...)"
              value={projDraft.project_url}
              onChange={(e) => setProjDraft({ ...projDraft, project_url: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Short summary & measurable impact"
              value={projDraft.summary}
              onChange={(e) => setProjDraft({ ...projDraft, summary: e.target.value })}
              className={inputCls}
            />
          </div>
          {projError && <p className="text-xs text-rose-500">{projError}</p>}
          <button
            type="button"
            onClick={addProject}
            className="px-4 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Project</span>
          </button>
        </div>
      </div>

      {/* Internships & Work Experience */}
      <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-3.5">
          <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
            <Briefcase className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Internships & Work Experience
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Record industry internships, part-time roles, and open-source fellowships.
            </p>
          </div>
        </div>

        <div className="space-y-2.5">
          {[...(profile.internships || []).map((x, i) => ({ ...x, _kind: "internships" as const, _idx: i })),
            ...(profile.work_experience || []).map((x, i) => ({ ...x, _kind: "work_experience" as const, _idx: i })),
          ].map((exp) => (
            <div
              key={`${exp._kind}-${exp.id || exp._idx}`}
              className="flex items-start justify-between gap-3 p-3.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-bold text-[#202B38] dark:text-slate-100">
                    {exp.role} — {exp.company}
                  </p>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300">
                    {exp._kind === "internships" ? "Internship" : "Work"}
                  </span>
                </div>
                <p className="text-xs text-[#64748B] dark:text-slate-400">
                  {[exp.location, [exp.start_date, exp.current ? "Present" : exp.end_date].filter(Boolean).join(" – ")]
                    .filter(Boolean)
                    .join(" • ")}
                </p>
                {exp.description && (
                  <p className="text-xs text-[#475569] dark:text-slate-300 mt-1">{exp.description}</p>
                )}
              </div>
              <button
                type="button"
                aria-label={`Remove ${exp.role} at ${exp.company}`}
                onClick={() => {
                  const arr = [...(profile[exp._kind] || [])];
                  arr.splice(exp._idx, 1);
                  onChange({ [exp._kind]: arr });
                }}
                className="p-1.5 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 rounded-lg shrink-0"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>

        <div className="p-4 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B] space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select
              value={expKind}
              onChange={(e) => setExpKind(e.target.value as "internships" | "work_experience")}
              className={inputCls}
            >
              <option value="internships">Internship</option>
              <option value="work_experience">Work Experience</option>
            </select>
            <input
              type="text"
              placeholder="Role / Title *"
              value={expDraft.role}
              onChange={(e) => setExpDraft({ ...expDraft, role: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Company / Organization *"
              value={expDraft.company}
              onChange={(e) => setExpDraft({ ...expDraft, company: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Location (e.g. Remote)"
              value={expDraft.location || ""}
              onChange={(e) => setExpDraft({ ...expDraft, location: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="Start (e.g. May 2025)"
              value={expDraft.start_date || ""}
              onChange={(e) => setExpDraft({ ...expDraft, start_date: e.target.value })}
              className={inputCls}
            />
            <input
              type="text"
              placeholder="End (e.g. Jul 2025)"
              disabled={expDraft.current}
              value={expDraft.current ? "Present" : expDraft.end_date || ""}
              onChange={(e) => setExpDraft({ ...expDraft, end_date: e.target.value })}
              className={inputCls}
            />
          </div>
          <div className="flex flex-col sm:flex-row sm:items-center gap-3">
            <input
              type="text"
              placeholder="Key deliverables or outcomes"
              value={expDraft.description || ""}
              onChange={(e) => setExpDraft({ ...expDraft, description: e.target.value })}
              className={`${inputCls} flex-1`}
            />
            <label className="inline-flex items-center gap-2 text-xs font-medium text-[#202B38] dark:text-slate-200 shrink-0">
              <input
                type="checkbox"
                checked={expDraft.current}
                onChange={(e) => setExpDraft({ ...expDraft, current: e.target.checked })}
                className="rounded border-slate-300"
              />
              <span>Currently active</span>
            </label>
            <button
              type="button"
              onClick={addExperience}
              className="px-4 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1.5 shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Experience</span>
            </button>
          </div>
        </div>
      </div>

      {/* Certifications & Achievements */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-4">
          <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-3.5">
            <Award className="w-5 h-5 text-[#123E63] dark:text-amber-300" />
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Certifications
            </h3>
          </div>
          {(profile.certifications || []).map((c, idx) => (
            <div
              key={c.id || `${c.name}-${idx}`}
              className="flex items-start justify-between gap-2 p-3 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
            >
              <div>
                <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">{c.name}</p>
                <p className="text-xs text-[#64748B] dark:text-slate-400">
                  {[c.issuer, c.issue_date].filter(Boolean).join(" • ")}
                </p>
              </div>
              <button
                type="button"
                aria-label={`Remove ${c.name}`}
                onClick={() => {
                  const next = [...(profile.certifications || [])];
                  next.splice(idx, 1);
                  onChange({ certifications: next });
                }}
                className="p-1 text-rose-500"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
          <div className="space-y-2.5 p-3.5 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]">
            <input
              type="text"
              placeholder="Certification name *"
              value={certDraft.name}
              onChange={(e) => setCertDraft({ ...certDraft, name: e.target.value })}
              className={inputCls}
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Issuer (e.g. AWS)"
                value={certDraft.issuer || ""}
                onChange={(e) => setCertDraft({ ...certDraft, issuer: e.target.value })}
                className={inputCls}
              />
              <input
                type="text"
                placeholder="Date (e.g. Mar 2026)"
                value={certDraft.issue_date || ""}
                onChange={(e) => setCertDraft({ ...certDraft, issue_date: e.target.value })}
                className={inputCls}
              />
            </div>
            <input
              type="url"
              placeholder="Credential URL (https://...)"
              value={certDraft.credential_url || ""}
              onChange={(e) => setCertDraft({ ...certDraft, credential_url: e.target.value })}
              className={inputCls}
            />
            {certError && <p className="text-xs text-rose-500">{certError}</p>}
            <button
              type="button"
              onClick={addCertification}
              className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Certification</span>
            </button>
          </div>
        </div>

        <div className="custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-4">
          <div className="flex items-center gap-2.5 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-3.5">
            <Trophy className="w-5 h-5 text-[#F5A623]" />
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Achievements & Hackathons
            </h3>
          </div>
          {(profile.achievements || []).map((a, idx) => (
            <div
              key={a.id || `${a.title}-${idx}`}
              className="flex items-start justify-between gap-2 p-3 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]"
            >
              <div>
                <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">{a.title}</p>
                <p className="text-xs text-[#64748B] dark:text-slate-400">
                  {[a.category, a.date].filter(Boolean).join(" • ")}
                </p>
                {a.description && (
                  <p className="text-xs text-[#475569] dark:text-slate-300 mt-1">{a.description}</p>
                )}
              </div>
              <button
                type="button"
                aria-label={`Remove ${a.title}`}
                onClick={() => {
                  const next = [...(profile.achievements || [])];
                  next.splice(idx, 1);
                  onChange({ achievements: next });
                }}
                className="p-1 text-rose-500"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
          <div className="space-y-2.5 p-3.5 rounded-xl border border-dashed border-[#CBD5E1] dark:border-[#1E324B] bg-[#F8FAFC] dark:bg-[#0D1A2B]">
            <input
              type="text"
              placeholder="Achievement title *"
              value={achDraft.title}
              onChange={(e) => setAchDraft({ ...achDraft, title: e.target.value })}
              className={inputCls}
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Category (e.g. Hackathon)"
                value={achDraft.category || ""}
                onChange={(e) => setAchDraft({ ...achDraft, category: e.target.value })}
                className={inputCls}
              />
              <input
                type="text"
                placeholder="Date"
                value={achDraft.date || ""}
                onChange={(e) => setAchDraft({ ...achDraft, date: e.target.value })}
                className={inputCls}
              />
            </div>
            <input
              type="text"
              placeholder="Brief highlight or ranking"
              value={achDraft.description || ""}
              onChange={(e) => setAchDraft({ ...achDraft, description: e.target.value })}
              className={inputCls}
            />
            <button
              type="button"
              onClick={addAchievement}
              className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold inline-flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Achievement</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
