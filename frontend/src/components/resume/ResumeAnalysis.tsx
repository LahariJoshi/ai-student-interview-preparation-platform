"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileSearch,
  History,
  Loader2,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { ResumeAnalysisData } from "@/types/resume";
import { getAnalysisModeMeta } from "@/lib/analysisMode";
import SuggestionList from "@/components/shared/SuggestionList";

interface ResumeAnalysisProps {
  resumeId: string;
  refreshTrigger?: number;
  initialAnalysis?: ResumeAnalysisData | null;
}

const SECTION_LABELS: Record<string, string> = {
  contact: "Contact Information",
  summary: "Summary / Objective",
  education: "Education",
  skills: "Skills",
  projects: "Projects",
  experience: "Experience",
  internships: "Internships",
  certifications: "Certifications",
  achievements: "Achievements",
  publications: "Publications",
  extracurricular: "Extracurricular Activities",
};

const SKILL_CATEGORY_LABELS: Record<string, string> = {
  programming_languages: "Programming Languages",
  web_technologies: "Web Technologies",
  ai_ml: "AI / Machine Learning",
  databases: "Databases",
  cloud_devops: "Cloud / DevOps",
  tools_platforms: "Tools / Platforms",
  core_cs: "Core Computer Science",
  soft_skills: "Soft Skills",
};

export default function ResumeAnalysis({
  resumeId,
  refreshTrigger = 0,
  initialAnalysis = null,
}: ResumeAnalysisProps) {
  const hasMatchingInitial = Boolean(initialAnalysis && initialAnalysis.resume_id === resumeId);
  const [analysis, setAnalysis] = useState<ResumeAnalysisData | null>(
    hasMatchingInitial ? initialAnalysis : null
  );
  const [isLoading, setIsLoading] = useState(!hasMatchingInitial);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initialAnalysis && initialAnalysis.resume_id === resumeId && refreshTrigger === 0) {
      setAnalysis(initialAnalysis);
      setIsLoading(false);
      setError(null);
      return;
    }

    const controller = new AbortController();
    let active = true;

    const load = async () => {
      setIsLoading(true);
      setError(null);

      try {
        const data = await apiFetch<ResumeAnalysisData>(
          `/resume/${resumeId}/analysis?t=${Date.now()}`,
          { cache: "no-store", signal: controller.signal }
        );
        if (!active) return;
        setAnalysis(data);
      } catch (err: any) {
        if (!active || err?.name === "AbortError") return;
        if (err?.status === 404) {
          setAnalysis(null);
        } else {
          setError(err?.message || "Failed to load resume analysis.");
        }
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    };

    load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [resumeId, refreshTrigger, initialAnalysis]);

  if (isLoading) {
    return (
      <div className="bg-[#F8F9FA] rounded-xl p-8 border border-[#E5E9EF] text-center text-[#8993A0] space-y-2">
        <Loader2 className="w-6 h-6 animate-spin text-[#123E63] mx-auto" />
        <p className="text-xs font-semibold">Evaluating resume metrics...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 flex items-start gap-2 text-xs">
        <AlertCircle className="w-4 h-4 shrink-0 text-red-500 mt-0.5" />
        <span>{error}</span>
      </div>
    );
  }

  if (!analysis) {
    return (
      <div className="bg-[#F8F9FA] rounded-xl p-8 text-center border border-[#E5E9EF] space-y-2">
        <FileSearch className="w-8 h-8 text-[#BCD3E6] mx-auto" />
        <h4 className="text-sm font-bold text-[#202B38]">Resume not analyzed yet</h4>
        <p className="text-xs text-[#8993A0]">
          Click &apos;Analyze&apos; on this verified resume above to generate your score breakdown.
        </p>
      </div>
    );
  }

  const sections = analysis.sections_json || {};
  const skills = analysis.skills_json || {};
  const gaps = analysis.gaps_json || [];
  const m4Advanced = analysis.quality_details_json?.m4_advanced;
  const v2 = analysis.quality_details_json?.v2_quality;
  const history = analysis.quality_details_json?.analysis_history || [];

  const modeMeta = getAnalysisModeMeta({
    analysisMode: v2?.analysis_mode,
    modelUsed: v2?.model_used,
    fallbackReason: v2?.fallback_reason,
    scoringVersion: v2?.scoring_version,
    isAts: false,
  });

  const badgeToneClass =
    modeMeta.tone === "hybrid"
      ? "bg-emerald-400/20 text-emerald-200 border border-emerald-300/30"
      : modeMeta.tone === "warning"
        ? "bg-amber-400/20 text-amber-200 border border-amber-300/30"
        : "bg-slate-400/20 text-slate-100 border border-slate-300/30";

  return (
    <div className="space-y-6">
      {/* Top Overall Quality Score Card (Navy Style) */}
      <div className="rounded-2xl bg-[#123E63] text-white p-6 shadow-navy-card space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-1">
              <span className="text-xs font-semibold text-[#BCD3E6] uppercase tracking-wider">
                Resume Quality Score
              </span>
              {v2?.scoring_version && (
                <span className="px-2 py-0.5 rounded-full bg-white/15 text-[10px] font-bold text-white">
                  {v2.scoring_version}
                </span>
              )}
              <span
                title={modeMeta.description}
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold inline-flex items-center gap-1 ${badgeToneClass}`}
              >
                <Cpu className="w-3 h-3" />
                {modeMeta.badgeLabel}
              </span>
            </div>

            <div className="text-4xl font-extrabold mt-1">
              {analysis.quality_score !== null ? `${Math.round(analysis.quality_score)} / 100` : "Processing"}
            </div>
            <p className="text-xs text-[#BCD3E6] mt-1">
              {analysis.quality_score !== null && analysis.quality_score >= 75
                ? "Strong resume quality with well-structured sections and practical engineering evidence."
                : "Actionable opportunities identified in project depth, skill evidence, and clarity."}
            </p>
            <p className="text-[11px] text-[#BCD3E6]/85 mt-1">{modeMeta.description}</p>
          </div>

          <div className="flex items-center gap-3">
            <div className="px-4 py-2 rounded-xl bg-white/10 border border-white/20 text-center">
              <div className="text-lg font-bold text-[#F5A623]">
                {v2?.skill_evidence
                  ? v2.skill_evidence.demonstrated_skills.length
                  : m4Advanced
                    ? m4Advanced.total_skills_detected
                    : 0}
              </div>
              <div className="text-[10px] text-[#BCD3E6]">
                {v2?.skill_evidence ? "Skills Demonstrated" : "Skills Detected"}
              </div>
            </div>
            <div className="px-4 py-2 rounded-xl bg-white/10 border border-white/20 text-center">
              <div className="text-lg font-bold text-white">
                {m4Advanced ? `${m4Advanced.sections_found}/${m4Advanced.sections_checked}` : "0"}
              </div>
              <div className="text-[10px] text-[#BCD3E6]">Sections Validated</div>
            </div>
          </div>
        </div>

        {modeMeta.fallbackNotice && (
          <div
            className={`rounded-xl px-3.5 py-2.5 text-[11px] flex items-start gap-2 ${
              modeMeta.tone === "warning"
                ? "bg-amber-500/15 border border-amber-300/30 text-amber-100"
                : "bg-white/10 border border-white/20 text-[#E5EFF7]"
            }`}
          >
            <AlertTriangle className="w-4 h-4 text-[#F5A623] shrink-0 mt-0.5" />
            <span>{modeMeta.fallbackNotice}</span>
          </div>
        )}
      </div>

      {/* Quality v2.0 Fixed 5-Pillar Breakdown */}
      {v2?.pillar_scores && (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
            Quality Rubric Pillars
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {Object.entries(v2.pillar_scores).map(([key, pillar]) => (
              <div key={key} className="p-3.5 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] space-y-1.5">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-bold text-[#123E63] leading-tight">
                    {pillar.label}
                  </span>
                  <span className="text-[10px] font-bold text-[#F5A623] shrink-0">
                    {pillar.weight_pct}%
                  </span>
                </div>
                <p className="text-lg font-extrabold text-[#202B38]">
                  {Math.round(pillar.score)} <span className="text-xs font-normal text-[#8993A0]">/ 100</span>
                </p>
                <div className="w-full h-1.5 rounded-full bg-[#E5E9EF] overflow-hidden">
                  <div
                    className="h-full bg-[#123E63] rounded-full"
                    style={{ width: `${Math.min(100, Math.max(0, pillar.score))}%` }}
                  />
                </div>
                <p className="text-[10px] text-[#8993A0]">
                  {pillar.source === "hybrid" ? "Hybrid (Det + AI)" : "Deterministic"}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Strengths & Weaknesses */}
      {v2 && (v2.strengths.length > 0 || v2.weaknesses.length > 0) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/50 space-y-2.5">
            <h4 className="text-xs font-bold text-emerald-800 uppercase tracking-wider flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              Verified Strengths
            </h4>
            {v2.strengths.length === 0 ? (
              <p className="text-xs text-[#8993A0]">No specific strengths captured yet.</p>
            ) : (
              <ul className="space-y-2 text-xs text-[#202B38]">
                {v2.strengths.map((st, idx) => (
                  <li key={idx} className="bg-white p-2.5 rounded-lg border border-emerald-100">
                    <p className="font-semibold">{st.statement}</p>
                    <p className="text-[11px] text-[#8993A0] mt-1">Evidence: {st.evidence_quote}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="p-4 rounded-xl border border-amber-200 bg-[#FFF6E8] space-y-2.5">
            <h4 className="text-xs font-bold text-amber-900 uppercase tracking-wider flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-[#F5A623]" />
              Identified Weaknesses
            </h4>
            {v2.weaknesses.length === 0 ? (
              <p className="text-xs text-[#8993A0]">No major structural weaknesses detected.</p>
            ) : (
              <ul className="space-y-2 text-xs text-[#202B38]">
                {v2.weaknesses.map((wk, idx) => (
                  <li key={idx} className="bg-white p-2.5 rounded-lg border border-amber-100">
                    <p className="font-semibold">{wk.statement}</p>
                    <p className="text-[11px] text-[#8993A0] mt-1">Evidence: {wk.evidence_quote}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {/* Contextual Skill Evidence */}
      {v2?.skill_evidence && (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
            Contextual Skill Depth
          </h4>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/40 space-y-2">
              <span className="text-[11px] font-bold text-emerald-800 uppercase">
                Demonstrated in Projects / Experience ({v2.skill_evidence.demonstrated_skills.length})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {v2.skill_evidence.demonstrated_skills.length > 0 ? (
                  v2.skill_evidence.demonstrated_skills.map((sk) => (
                    <span
                      key={sk}
                      className="px-2.5 py-0.5 rounded-md bg-white border border-emerald-200 text-xs font-semibold text-emerald-800"
                    >
                      ✓ {sk}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-[#8993A0]">
                    No skills yet linked to concrete project or experience bullets.
                  </span>
                )}
              </div>
            </div>

            <div className="p-4 rounded-xl border border-amber-200 bg-[#FFF6E8] space-y-2">
              <span className="text-[11px] font-bold text-amber-900 uppercase">
                Listed Only — Needs Practical Evidence ({v2.skill_evidence.listed_only_skills.length})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {v2.skill_evidence.listed_only_skills.length > 0 ? (
                  v2.skill_evidence.listed_only_skills.map((sk) => (
                    <span
                      key={sk}
                      className="px-2.5 py-0.5 rounded-md bg-white border border-amber-200 text-xs font-semibold text-[#202B38]"
                    >
                      {sk}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-[#8993A0]">
                    All listed skills are supported by project or internship context.
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Evidence-Backed Improvement Suggestions */}
      {v2?.suggestions && (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
            Evidence-Backed Improvement Suggestions
          </h4>
          <SuggestionList
            suggestions={v2.suggestions}
            emptyMessage="No critical improvement suggestions detected."
          />
        </div>
      )}

      {/* Section Completeness */}
      <div className="space-y-3">
        <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
          Section Completeness
        </h4>

        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
          {Object.entries(SECTION_LABELS).map(([key, label]) => {
            const detected = sections[key] === true;
            return (
              <div
                key={key}
                className={`p-2.5 rounded-xl border flex items-center justify-between text-xs font-medium ${
                  detected
                    ? "bg-emerald-50/70 border-emerald-200 text-[#202B38]"
                    : "bg-[#F8F9FA] border-[#E5E9EF] text-[#8993A0]"
                }`}
              >
                <span>{label}</span>
                {detected ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                ) : (
                  <XCircle className="w-4 h-4 text-slate-300" />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Detected Skills by Category */}
      <div className="space-y-3">
        <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
          Detected Technical Skills
        </h4>

        {Object.keys(skills).length === 0 ? (
          <p className="text-xs text-[#8993A0]">No recognized technical skills detected.</p>
        ) : (
          <div className="space-y-3">
            {Object.entries(skills).map(([category, skillList]) => {
              if (!skillList || skillList.length === 0) return null;
              return (
                <div key={category} className="p-3 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
                  <span className="text-[11px] font-bold text-[#123E63] uppercase tracking-wider block mb-1.5">
                    {SKILL_CATEGORY_LABELS[category] || category}
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {skillList.map((skill) => (
                      <span
                        key={skill}
                        className="px-2.5 py-0.5 rounded-md bg-white border border-[#E5E9EF] text-xs font-semibold text-[#202B38] shadow-2xs"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Legacy Structural Gaps (fallback when v2 suggestions absent) */}
      {!v2?.suggestions && gaps.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-[#202B38] uppercase tracking-wider">
            Targeted Improvement Areas
          </h4>
          <div className="space-y-2">
            {gaps.map((gap, index) => (
              <div
                key={`${gap.category}-${index}`}
                className="p-3 rounded-xl border border-amber-200 bg-[#FFF6E8] flex items-start gap-2.5 text-xs text-[#202B38]"
              >
                <AlertCircle className="w-4 h-4 text-[#F5A623] shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold uppercase tracking-wider text-[10px] text-[#F5A623] block">
                    {gap.category}
                  </span>
                  <p className="mt-0.5">{gap.message}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Compact Analysis History (latest 5 snapshots) */}
      {history.length > 0 && (
        <div className="space-y-3 pt-2 border-t border-[#E5E9EF]">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-bold text-[#8993A0] uppercase tracking-wider flex items-center gap-1.5">
              <History className="w-3.5 h-3.5 text-[#123E63]" />
              Previous Quality Snapshots (Latest {history.length})
            </h4>
            {v2?.evidence_validation && (
              <span className="text-[10px] text-[#8993A0] inline-flex items-center gap-1">
                <ShieldCheck className="w-3 h-3 text-emerald-600" />
                Grounding {Math.round((v2.evidence_validation.grounding_rate || 0) * 100)}%
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {history.map((snap, idx) => (
              <div
                key={`${snap.analyzed_at}-${idx}`}
                className="p-2.5 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] flex items-center justify-between text-xs"
              >
                <div>
                  <p className="font-bold text-[#202B38]">{Math.round(snap.score)} / 100</p>
                  <p className="text-[10px] text-[#8993A0]">
                    {snap.scoring_version} &bull; {snap.analysis_mode}
                    {snap.model_used ? ` (${snap.model_used})` : ""}
                  </p>
                </div>
                <span className="text-[10px] text-[#8993A0]">
                  {new Date(snap.analyzed_at).toLocaleDateString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
