"use client";

import React from "react";
import { CheckCircle2, AlertTriangle, Cpu, FileCheck2, Compass } from "lucide-react";
import { ATSAnalysisResult } from "@/types/ats";
import { getAnalysisModeMeta } from "@/lib/analysisMode";
import SuggestionList from "@/components/shared/SuggestionList";

interface ATSResultProps {
  result: ATSAnalysisResult;
}

export default function ATSResult({ result }: ATSResultProps) {
  const keywordMatchMode =
    result.keyword_match_mode ??
    result.jd_requirements?.keyword_match_mode ??
    "taxonomy";

  const isInsufficientSignal =
    keywordMatchMode === "insufficient_jd_signal" ||
    result.analysis_status === "insufficient_jd_signal" ||
    result.ats_score === null;

  const isNonTaxonomyFallback =
    !isInsufficientSignal &&
    (keywordMatchMode === "non_taxonomy_overlap_fallback" ||
      result.jd_requirements?.has_recognized_jd_skills === false);

  const modeMeta = getAnalysisModeMeta({
    analysisMode: result.analysis_mode,
    modelUsed: result.model_used,
    fallbackReason: result.fallback_reason,
    scoringVersion: result.scoring_version,
    isAts: true,
  });

  const badgeToneClass =
    modeMeta.tone === "hybrid"
      ? "bg-emerald-400/20 text-emerald-200 border border-emerald-300/30"
      : modeMeta.tone === "warning"
        ? "bg-amber-400/20 text-amber-200 border border-amber-300/30"
        : "bg-slate-400/20 text-slate-100 border border-slate-300/30";

  if (isInsufficientSignal) {
    return (
      <div className="space-y-6">
        <div className="rounded-2xl bg-amber-50 border border-amber-300 text-amber-950 p-6 flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
              <h3 className="text-lg font-extrabold tracking-tight">
                Insufficient Job Description Information
              </h3>
            </div>
            <p className="text-xs sm:text-sm text-amber-900 leading-relaxed">
              {result.insufficient_jd_reason ||
                "The provided job description does not contain enough meaningful role or skill requirements to calculate a reliable ATS match. Please update the job description with relevant responsibilities, required skills, and technologies, then analyze again."}
            </p>
          </div>

          <div className="px-3.5 py-1.5 rounded-full bg-amber-100 border border-amber-300 text-xs font-bold text-amber-900 shrink-0 self-start">
            Score Unavailable
          </div>
        </div>

        <div className="space-y-3">
          <h4 className="text-xs font-bold text-[#8993A0] uppercase tracking-wider">
            Diagnostic Signals Only (Overall ATS Match Score Withheld)
          </h4>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">ATS Parseability</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.formatting_score || 0)}%
              </p>
            </div>

            <div className="p-4 rounded-xl border border-amber-200 bg-amber-50/60">
              <p className="text-[11px] font-semibold text-amber-800">Keyword Match</p>
              <p className="text-sm font-bold text-amber-900 mt-1.5">Unavailable</p>
            </div>

            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Semantic Signal</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.semantic_similarity_score || 0)}%
              </p>
            </div>

            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Action &amp; Impact</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.action_impact_score || 0)}%
              </p>
            </div>
          </div>
        </div>

        {result.suggestions && result.suggestions.length > 0 && (
          <div className="space-y-3">
            <h4 className="text-xs font-bold text-[#202B38] uppercase tracking-wider">
              Next Steps
            </h4>
            <SuggestionList suggestions={result.suggestions} />
          </div>
        )}
      </div>
    );
  }

  const atsScore = Math.round(result.ats_score || 0);
  const matchTier =
    atsScore >= 75
      ? {
          label: "Strong Match",
          dotClass: "text-emerald-400",
          description: "Strong alignment with role requirements and screening keywords.",
        }
      : atsScore >= 50
        ? {
            label: "Moderate Match",
            dotClass: "text-[#F5A623]",
            description: "Moderate alignment. Incorporate missing skills and concrete project evidence to improve match.",
          }
        : {
            label: "Low Match",
            dotClass: "text-rose-300",
            description: "Limited alignment with the target job description. Review missing skills and role framing.",
          };

  const isNonTaxonomyMode = isNonTaxonomyFallback;
  const skillAnalysis = result.skill_analysis;

  return (
    <div className="space-y-6">
      {/* Top Banner (Solid Navy Card) */}
      <div className="rounded-2xl bg-[#123E63] text-white p-6 shadow-navy-card space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-1">
              <span className="text-xs font-semibold text-[#BCD3E6] uppercase tracking-wider">
                Job Description ATS Match
              </span>
              {result.scoring_version && (
                <span className="px-2 py-0.5 rounded-full bg-white/15 text-[10px] font-bold text-white">
                  {result.scoring_version}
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
              {atsScore}
              <span className="text-xl text-[#BCD3E6] font-normal ml-1">/ 100</span>
            </div>
            <p className="text-xs text-[#BCD3E6] mt-1">{matchTier.description}</p>
            <p className="text-[11px] text-[#BCD3E6]/85 mt-1">{modeMeta.description}</p>
          </div>

          <div className="flex items-center gap-2 self-start sm:self-auto">
            <div className="px-3.5 py-1.5 rounded-full bg-white/10 border border-white/20 text-xs font-bold text-white flex items-center gap-1.5">
              {atsScore >= 50 ? (
                <CheckCircle2 className={`w-4 h-4 ${matchTier.dotClass}`} />
              ) : (
                <AlertTriangle className={`w-4 h-4 ${matchTier.dotClass}`} />
              )}
              <span>{matchTier.label}</span>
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

      {/* Role & Domain Alignment Summary */}
      {result.role_alignment_summary && (
        <div className="p-4 rounded-xl border border-[#BCD3E6] bg-[#F0F5FA] flex items-start gap-2.5 text-xs text-[#202B38]">
          <Compass className="w-4 h-4 text-[#123E63] shrink-0 mt-0.5" />
          <div>
            <span className="font-bold text-[#123E63] block mb-0.5">Role &amp; Domain Alignment</span>
            <p className="leading-relaxed">{result.role_alignment_summary}</p>
          </div>
        </div>
      )}

      {/* ATS v2.0 Pillar Breakdown (or Milestone 1 component scores fallback) */}
      <div className="space-y-3">
        <h4 className="text-xs font-bold text-[#8993A0] uppercase tracking-wider">
          {result.pillar_breakdown ? "ATS Rubric Pillars" : "Multi-Factor Score Components"}
        </h4>

        {result.pillar_breakdown ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {Object.entries(result.pillar_breakdown).map(([key, pillar]) => (
              <div key={key} className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] space-y-1.5">
                <div className="flex items-center justify-between gap-1">
                  <p className="text-[11px] font-bold text-[#123E63]">{pillar.label}</p>
                  <span className="text-[10px] font-bold text-[#F5A623]">{pillar.weight_pct}%</span>
                </div>
                <p className="text-xl font-extrabold text-[#202B38]">
                  {pillar.score !== null ? `${Math.round(pillar.score)}%` : "N/A"}
                </p>
                <p className="text-[10px] text-[#8993A0]">
                  {pillar.source === "hybrid" ? "Hybrid (Det + AI)" : "Deterministic"}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Formatting</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.formatting_score || 0)}%
              </p>
            </div>

            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Keyword Match</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.keyword_match_score || 0)}%
              </p>
            </div>

            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Semantic Similarity</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.semantic_similarity_score || 0)}%
              </p>
            </div>

            <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA]">
              <p className="text-[11px] font-semibold text-[#8993A0]">Action &amp; Impact</p>
              <p className="text-xl font-bold text-[#202B38] mt-0.5">
                {Math.round(result.action_impact_score || 0)}%
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Matched vs Missing Skills */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Matched */}
        <div className="p-5 rounded-xl border border-emerald-200 bg-emerald-50/50 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              <h4 className="text-xs font-bold text-emerald-800 uppercase tracking-wider">
                Matched Skills ({result.matched_skills?.length || 0})
              </h4>
            </div>
            {skillAnalysis && skillAnalysis.demonstrated_matched_skills.length > 0 && (
              <span className="text-[10px] font-semibold text-emerald-700">
                {skillAnalysis.demonstrated_matched_skills.length} demonstrated in projects
              </span>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {result.matched_skills && result.matched_skills.length > 0 ? (
              result.matched_skills.map((skill, i) => {
                const isDemonstrated = skillAnalysis?.demonstrated_matched_skills?.some(
                  (s) => s.toLowerCase() === skill.toLowerCase()
                );
                return (
                  <span
                    key={i}
                    className={`px-2.5 py-1 rounded-md bg-white border text-xs font-semibold shadow-2xs ${
                      isDemonstrated
                        ? "border-emerald-300 text-emerald-800"
                        : "border-emerald-200 text-emerald-700"
                    }`}
                    title={
                      isDemonstrated
                        ? "Demonstrated in project or experience text"
                        : "Matched in skills list"
                    }
                  >
                    ✓ {skill}
                    {isDemonstrated ? " • Applied" : ""}
                  </span>
                );
              })
            ) : (
              <p className="text-xs text-[#8993A0]">
                {isNonTaxonomyMode
                  ? "No standardized technical taxonomy skills detected in this job description; keyword match uses general domain-term overlap."
                  : "No direct keyword matches found."}
              </p>
            )}
          </div>
        </div>

        {/* Missing */}
        <div className="p-5 rounded-xl border border-amber-200 bg-[#FFF6E8] space-y-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-[#F5A623]" />
            <h4 className="text-xs font-bold text-amber-900 uppercase tracking-wider">
              Missing Target Skills ({result.missing_skills?.length || 0})
            </h4>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {result.missing_skills && result.missing_skills.length > 0 ? (
              result.missing_skills.map((skill, i) => {
                const isPreferred = skillAnalysis?.missing_preferred?.some(
                  (s) => s.toLowerCase() === skill.toLowerCase()
                );
                return (
                  <span
                    key={i}
                    className="px-2.5 py-1 rounded-md bg-white border border-amber-200 text-xs font-semibold text-[#202B38] shadow-2xs"
                  >
                    + {skill}
                    {isPreferred ? " (Preferred)" : ""}
                  </span>
                );
              })
            ) : (
              <p className="text-xs text-[#8993A0]">
                {isNonTaxonomyMode
                  ? "No specific technical taxonomy skills required by this job description."
                  : "Great job! All target job skills detected."}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Formatting & Parseability Feedback */}
      {result.formatting_feedback &&
        (result.formatting_feedback.strengths.length > 0 ||
          result.formatting_feedback.issues.length > 0) && (
          <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] space-y-2.5 text-xs">
            <h4 className="font-bold text-[#123E63] uppercase tracking-wider flex items-center gap-1.5">
              <FileCheck2 className="w-4 h-4 text-[#123E63]" />
              Formatting &amp; ATS Parseability Feedback
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {result.formatting_feedback.strengths.length > 0 && (
                <ul className="space-y-1 text-emerald-800">
                  {result.formatting_feedback.strengths.slice(0, 4).map((s, idx) => (
                    <li key={idx}>✓ {s}</li>
                  ))}
                </ul>
              )}
              {result.formatting_feedback.issues.length > 0 && (
                <ul className="space-y-1 text-amber-900">
                  {result.formatting_feedback.issues.slice(0, 4).map((issue, idx) => (
                    <li key={idx}>• {issue}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}

      {/* Evidence-Backed ATS Improvement Suggestions */}
      {result.suggestions && result.suggestions.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-xs font-bold text-[#202B38] uppercase tracking-wider">
            Evidence-Backed ATS Improvement Suggestions
          </h4>
          <SuggestionList suggestions={result.suggestions} />
        </div>
      )}
    </div>
  );
}
