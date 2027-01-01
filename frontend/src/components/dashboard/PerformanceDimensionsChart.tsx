"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BarChart3, Info } from "lucide-react";
import { MetricSummary } from "@/types/dashboard";

interface PerformanceDimensionsChartProps {
  metrics: MetricSummary | null;
  isLoading?: boolean;
}

interface DimensionBar {
  id: string;
  label: string;
  value: number | null;
  detail: string;
  tooltip: string;
  barClass: string;
  badgeClass: string;
}

export default function PerformanceDimensionsChart({
  metrics,
  isLoading = false,
}: PerformanceDimensionsChartProps) {
  const [activeId, setActiveId] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-4 animate-pulse">
        <div className="flex items-center justify-between">
          <div className="h-4 bg-slate-200 dark:bg-slate-700 rounded w-48" />
          <div className="h-3 bg-slate-200 dark:bg-slate-700 rounded w-24" />
        </div>
        <div className="space-y-3">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="space-y-1.5">
              <div className="h-3 bg-slate-200 dark:bg-slate-700 rounded w-1/3" />
              <div className="h-2.5 bg-slate-100 dark:bg-slate-800 rounded-full w-full" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  const m = metrics;
  const codingAttempted = m?.coding_attempted ?? 0;
  const codingSolved = m?.coding_solved ?? 0;
  const codingTotal = m?.coding_total ?? 0;
  const codingBankPct = m?.coding_solve_rate ?? 0;
  const interviewCount = m?.interview_count ?? 0;

  const dimensions: DimensionBar[] = [
    {
      id: "ats",
      label: "Resume ATS Match",
      value: m?.ats_score ?? null,
      detail: m?.ats_score !== null && m?.ats_score !== undefined ? `${m.ats_scans_count ?? 1} ATS scan(s)` : "Not evaluated",
      tooltip: "Latest ATS keyword & role compatibility score (0–100%).",
      barClass: "bg-[#123E63] dark:bg-sky-400",
      badgeClass: "text-[#123E63] dark:text-sky-300",
    },
    {
      id: "resume_quality",
      label: "Resume Quality",
      value: m?.resume_quality_score ?? null,
      detail:
        m?.resume_quality_score !== null && m?.resume_quality_score !== undefined
          ? `${m.resume_analyses_count ?? 1} resume review(s)`
          : "Not evaluated",
      tooltip: "Structural, formatting, and content quality score (0–100%).",
      barClass: "bg-indigo-600 dark:bg-indigo-400",
      badgeClass: "text-indigo-700 dark:text-indigo-300",
    },
    {
      id: "coding",
      label: "Coding Attempt Accuracy",
      value: m?.coding_accuracy ?? null,
      detail:
        codingAttempted > 0
          ? `${codingSolved}/${codingAttempted} attempted solved · ${codingBankPct.toFixed(1)}% of ${codingTotal} bank`
          : "No coding attempts",
      tooltip: `Percentage of attempted coding problems solved (${codingSolved}/${codingAttempted}). Bank coverage across ${codingTotal} total problems is ${codingBankPct.toFixed(1)}%.`,
      barClass: "bg-emerald-500",
      badgeClass: "text-emerald-600 dark:text-emerald-400",
    },
    {
      id: "interview",
      label: "Mock Interview Delivery",
      value: m?.interview_avg_score ?? null,
      detail: interviewCount > 0 ? `${interviewCount} completed session(s)` : "No sessions",
      tooltip: `Average overall score across ${interviewCount} completed mock interview(s) (0–100%).`,
      barClass: "bg-[#F5A623]",
      badgeClass: "text-[#D97706] dark:text-amber-300",
    },
    {
      id: "communication",
      label: "Interview Communication",
      value: m?.interview_communication_avg ?? null,
      detail:
        m?.interview_communication_avg !== null && m?.interview_communication_avg !== undefined
          ? "Rubric clarity & structure"
          : "No sessions",
      tooltip: "Average communication & answer clarity score across mock interviews (0–100%).",
      barClass: "bg-teal-500 dark:bg-teal-400",
      badgeClass: "text-teal-600 dark:text-teal-300",
    },
    {
      id: "voice_fluency",
      label: "Voice Fluency",
      value: m?.interview_voice_fluency_avg ?? null,
      detail:
        m?.interview_voice_fluency_avg !== null && m?.interview_voice_fluency_avg !== undefined
          ? "Speech cadence & delivery"
          : "No voice sessions",
      tooltip: "Average vocal fluency score from recorded voice interview responses (0–100%).",
      barClass: "bg-amber-600 dark:bg-amber-400",
      badgeClass: "text-amber-700 dark:text-amber-300",
    },
  ];

  const hasAnyDimension = dimensions.some(
    (d) => d.value !== null && d.value !== undefined
  );
  const activeDim = dimensions.find((d) => d.id === activeId) || null;

  return (
    <section
      aria-label="Performance Dimensions Breakdown"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between space-y-4 flex-1"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 flex items-center justify-center text-[#123E63] dark:text-sky-400 shrink-0">
            <BarChart3 className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100 tracking-tight">
              Performance Dimensions
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Verified 0–100% diagnostic percentages across resume, coding, and interview pillars
            </p>
          </div>
        </div>

        <span className="text-[10px] font-semibold px-2.5 py-1 rounded-full bg-[#F1F3F6] dark:bg-[#0B1522] text-[#8993A0] dark:text-slate-400 border border-[#E5E9EF] dark:border-[#1E324B] self-start sm:self-auto shrink-0">
          0–100% Scale
        </span>
      </div>

      {!hasAnyDimension ? (
        <div className="py-6 px-4 rounded-xl border border-dashed border-[#BCD3E6] dark:border-[#1E324B] bg-[#F8F9FA] dark:bg-[#0B1522] text-center space-y-2.5">
          <Info className="w-5 h-5 text-[#123E63] dark:text-sky-400 mx-auto" />
          <p className="text-xs font-bold text-[#202B38] dark:text-slate-100">
            No Diagnostic Scores Recorded Yet
          </p>
          <p className="text-[11px] text-[#8993A0] dark:text-slate-400 max-w-md mx-auto">
            Complete an ATS scan, attempt coding challenges, or finish a mock interview to populate your horizontal dimension breakdown.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
            <Link
              href="/resume"
              className="px-3 py-1.5 rounded-lg bg-[#123E63] text-white text-[11px] font-bold hover:bg-[#0D3557] transition"
            >
              Scan Resume
            </Link>
            <Link
              href="/coding"
              className="px-3 py-1.5 rounded-lg bg-[#F5A623] text-white text-[11px] font-bold hover:bg-[#E09212] transition"
            >
              Practice Coding
            </Link>
            <Link
              href="/interview"
              className="px-3 py-1.5 rounded-lg bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 text-[11px] font-bold hover:bg-slate-50 dark:hover:bg-[#172A42] transition"
            >
              Start Interview
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {dimensions.map((dim) => {
            const hasVal = dim.value !== null && dim.value !== undefined;
            const pct = hasVal ? Math.min(100, Math.max(0, Math.round((dim.value as number) * 10) / 10)) : 0;
            const isHovered = activeId === dim.id;

            return (
              <div
                key={dim.id}
                tabIndex={0}
                role="group"
                aria-label={`${dim.label}: ${hasVal ? `${Math.round(pct)}%` : "Pending"}`}
                onMouseEnter={() => setActiveId(dim.id)}
                onMouseLeave={() => setActiveId(null)}
                onFocus={() => setActiveId(dim.id)}
                onBlur={() => setActiveId(null)}
                title={dim.tooltip}
                className={`rounded-xl px-3 py-2 transition cursor-default focus:outline-none focus-visible:ring-2 focus-visible:ring-[#F5A623] ${
                  isHovered ? "bg-[#F8F9FA] dark:bg-[#0B1522]" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-xs mb-1.5">
                  <div className="flex items-baseline gap-2 min-w-0">
                    <span className="font-semibold text-[#202B38] dark:text-slate-100 truncate">
                      {dim.label}
                    </span>
                    <span className="text-[10px] text-[#8993A0] dark:text-slate-400 hidden sm:inline truncate">
                      {dim.detail}
                    </span>
                  </div>
                  <span
                    className={`font-extrabold shrink-0 tabular-nums ${
                      hasVal ? dim.badgeClass : "text-[#8993A0] dark:text-slate-500 font-semibold"
                    }`}
                  >
                    {hasVal ? `${Math.round(pct)}%` : "Pending"}
                  </span>
                </div>

                {/* Horizontal Bar Track */}
                <div className="relative w-full h-2.5 bg-[#F1F3F6] dark:bg-[#0B1522] rounded-full overflow-hidden border border-[#E5E9EF] dark:border-[#1E324B]">
                  {/* Subtle 25 / 50 / 75% reference ticks */}
                  <span className="absolute left-1/4 inset-y-0 w-px bg-[#E5E9EF] dark:bg-[#1E324B] pointer-events-none" />
                  <span className="absolute left-1/2 inset-y-0 w-px bg-[#E5E9EF] dark:bg-[#1E324B] pointer-events-none" />
                  <span className="absolute left-3/4 inset-y-0 w-px bg-[#E5E9EF] dark:bg-[#1E324B] pointer-events-none" />

                  {hasVal && (
                    <div
                      className={`relative z-10 h-full ${dim.barClass} rounded-full transition-all duration-500`}
                      style={{ width: `${pct > 0 ? Math.max(pct, 2) : 0}%` }}
                    />
                  )}
                </div>
              </div>
            );
          })}

          {/* Scale ticks + Active Hover/Focus Detail */}
          <div className="pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[10px] text-[#8993A0] dark:text-slate-400">
            <div className="flex items-center justify-between sm:justify-start sm:gap-6 font-mono">
              <span>0%</span>
              <span>25%</span>
              <span>50%</span>
              <span>75%</span>
              <span>100%</span>
            </div>
            <span className="truncate text-[#505D6F] dark:text-slate-300 font-medium">
              {activeDim ? activeDim.tooltip : "Hover or focus any bar to inspect calculation details."}
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
