"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ReadinessBreakdown } from "@/types/dashboard";

interface ReadinessSidePanelProps {
  score: number;
  atsScore?: number | null;
  resumeQualityScore?: number | null;
  codingSolveRate?: number;
  codingAccuracy?: number | null;
  interviewScore?: number | null;
  interviewCommunicationAvg?: number | null;
  interviewVoiceFluencyAvg?: number | null;
  breakdown?: ReadinessBreakdown | null;
  isLoading?: boolean;
}

export default function ReadinessSidePanel({
  score,
  atsScore,
  resumeQualityScore,
  codingSolveRate,
  codingAccuracy = null,
  interviewScore,
  interviewCommunicationAvg,
  interviewVoiceFluencyAvg,
  breakdown,
  isLoading = false,
}: ReadinessSidePanelProps) {
  if (isLoading) {
    return (
      <div className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between h-full animate-pulse">
        <div className="flex flex-col items-center py-4">
          <div className="w-[152px] h-[152px] rounded-full border-[16px] border-slate-200 dark:border-slate-700" />
        </div>
        <div className="space-y-3 my-4">
          {[1, 2, 3, 4, 5].map((n) => (
            <div key={n} className="h-8 bg-slate-100 dark:bg-slate-800 rounded-lg" />
          ))}
        </div>
        <div className="h-10 bg-slate-200 dark:bg-slate-700 rounded-xl" />
      </div>
    );
  }

  const percentage = Math.min(100, Math.max(0, Math.round(score)));

  // SVG Circular progress math (accurate 0-100% ring)
  const size = 160;
  const strokeWidth = 16;
  const center = size / 2;
  const radius = center - strokeWidth;
  const circumference = 2 * Math.PI * radius;

  // True proportional weighted segments if breakdown available, summing cleanly to percentage
  const atsContrib = breakdown ? Math.max(0, breakdown.ats_contribution) : atsScore ? atsScore * 0.3 : 0;
  const codingContrib = breakdown
    ? Math.max(0, breakdown.coding_contribution)
    : codingSolveRate !== undefined
    ? codingSolveRate * 0.35
    : 0;
  const interviewContrib = breakdown
    ? Math.max(0, breakdown.interview_contribution)
    : interviewScore
    ? interviewScore * 0.35
    : 0;

  const totalContrib = atsContrib + codingContrib + interviewContrib;
  const hasWeightedArcs = totalContrib > 0;

  const atsArcLen = (Math.min(100, atsContrib) / 100) * circumference;
  const codingArcLen = (Math.min(100, codingContrib) / 100) * circumference;
  const interviewArcLen = (Math.min(100, interviewContrib) / 100) * circumference;

  const effectiveCodingSolveRate =
    codingSolveRate !== undefined && codingSolveRate !== null ? codingSolveRate : null;

  const items = [
    {
      label: "Resume ATS Match",
      sub: "30% weight",
      value: atsScore !== null && atsScore !== undefined ? `${Math.round(atsScore)}%` : "Pending",
      status: atsScore !== null && atsScore !== undefined ? (atsScore >= 70 ? "good" : "warning") : "pending",
    },
    {
      label: "Coding Bank Solve Rate",
      sub:
        codingAccuracy !== null && codingAccuracy !== undefined
          ? `35% weight · ${Math.round(codingAccuracy)}% attempted solved`
          : "35% weight",
      value:
        effectiveCodingSolveRate !== null
          ? `${effectiveCodingSolveRate.toFixed(1)}%`
          : codingAccuracy !== null && codingAccuracy !== undefined
          ? `${Math.round(codingAccuracy)}%`
          : "Pending",
      status:
        (effectiveCodingSolveRate ?? codingAccuracy ?? 0) >= 60
          ? "good"
          : (effectiveCodingSolveRate ?? codingAccuracy) !== null
          ? "warning"
          : "pending",
    },
    {
      label: "Mock Interview Delivery",
      sub: "35% weight",
      value: interviewScore !== null && interviewScore !== undefined ? `${Math.round(interviewScore)}%` : "Pending",
      status:
        interviewScore !== null && interviewScore !== undefined
          ? interviewScore >= 70
            ? "good"
            : "warning"
          : "pending",
    },
    {
      label: "Resume Quality",
      sub: "Diagnostic",
      value:
        resumeQualityScore !== null && resumeQualityScore !== undefined
          ? `${Math.round(resumeQualityScore)}%`
          : "Pending",
      status:
        resumeQualityScore !== null && resumeQualityScore !== undefined
          ? resumeQualityScore >= 70
            ? "good"
            : "warning"
          : "pending",
    },
    {
      label: "Interview Communication",
      sub: "Diagnostic",
      value:
        interviewCommunicationAvg !== null && interviewCommunicationAvg !== undefined
          ? `${Math.round(interviewCommunicationAvg)}%`
          : "Pending",
      status:
        interviewCommunicationAvg !== null && interviewCommunicationAvg !== undefined
          ? interviewCommunicationAvg >= 70
            ? "good"
            : "warning"
          : "pending",
    },
    {
      label: "Voice Fluency",
      sub: "Speech analysis",
      value:
        interviewVoiceFluencyAvg !== null && interviewVoiceFluencyAvg !== undefined
          ? `${Math.round(interviewVoiceFluencyAvg)}%`
          : "Pending",
      status:
        interviewVoiceFluencyAvg !== null && interviewVoiceFluencyAvg !== undefined
          ? interviewVoiceFluencyAvg >= 70
            ? "good"
            : "warning"
          : "pending",
    },
  ];

  return (
    <div className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between h-full">
      <div>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-bold text-[#202B38] dark:text-slate-100">Readiness Index</h3>
          <span className="text-[11px] font-semibold text-[#8993A0] dark:text-slate-400">
            {breakdown ? `${breakdown.active_modules_count}/${breakdown.total_modules_count} Pillars Active` : "3-Pillar Model"}
          </span>
        </div>

        {/* Circular Donut Ring Chart */}
        <div className="flex flex-col items-center justify-center pt-1 pb-3">
          <div className="relative w-[160px] h-[160px] flex items-center justify-center">
            <svg className="w-full h-full -rotate-90 transform" viewBox={`0 0 ${size} ${size}`}>
              <circle
                cx={center}
                cy={center}
                r={radius}
                fill="transparent"
                stroke="currentColor"
                className="text-[#F1F3F6] dark:text-slate-800"
                strokeWidth={strokeWidth}
              />

              {hasWeightedArcs ? (
                <>
                  {atsArcLen > 0 && (
                    <circle
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="transparent"
                      stroke="currentColor"
                      strokeWidth={strokeWidth}
                      strokeDasharray={`${atsArcLen} ${circumference}`}
                      strokeDashoffset={0}
                      strokeLinecap="butt"
                      className="text-[#123E63] dark:text-sky-400 transition-all duration-700 ease-out"
                    />
                  )}
                  {codingArcLen > 0 && (
                    <circle
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="transparent"
                      stroke="#10B981"
                      strokeWidth={strokeWidth}
                      strokeDasharray={`${codingArcLen} ${circumference}`}
                      strokeDashoffset={-atsArcLen}
                      strokeLinecap="butt"
                      className="transition-all duration-700 ease-out"
                    />
                  )}
                  {interviewArcLen > 0 && (
                    <circle
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="transparent"
                      stroke="#F5A623"
                      strokeWidth={strokeWidth}
                      strokeDasharray={`${interviewArcLen} ${circumference}`}
                      strokeDashoffset={-(atsArcLen + codingArcLen)}
                      strokeLinecap="butt"
                      className="transition-all duration-700 ease-out"
                    />
                  )}
                </>
              ) : (
                <circle
                  cx={center}
                  cy={center}
                  r={radius}
                  fill="transparent"
                  stroke="currentColor"
                  strokeWidth={strokeWidth}
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference * (1 - percentage / 100)}
                  strokeLinecap="round"
                  className="text-[#123E63] dark:text-sky-400 transition-all duration-700 ease-out"
                />
              )}
            </svg>

            <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="text-3xl font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
                {percentage}%
              </span>
              <span className="text-[10px] font-semibold text-[#8993A0] dark:text-slate-400 uppercase tracking-wider">
                Readiness
              </span>
            </div>
          </div>

          <div className="flex items-center justify-center gap-3 text-[10px] text-[#8993A0] dark:text-slate-400 mt-1">
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-[#123E63] dark:bg-sky-400" /> ATS
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-emerald-500" /> Coding
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-[#F5A623]" /> Interview
            </span>
          </div>
        </div>
      </div>

      {/* Breakdown List */}
      <div className="space-y-2 my-3">
        {items.map((item, index) => (
          <div
            key={index}
            className="flex items-center justify-between py-2 border-b border-[#E5E9EF] dark:border-[#1E324B] last:border-b-0 text-xs"
          >
            <div className="min-w-0 pr-2">
              <div className="text-[#202B38] dark:text-slate-200 font-semibold truncate">{item.label}</div>
              <div className="text-[10px] text-[#8993A0] dark:text-slate-400 truncate">{item.sub}</div>
            </div>
            <span
              className={`font-bold shrink-0 ${
                item.status === "good"
                  ? "text-emerald-600 dark:text-emerald-400"
                  : item.status === "warning"
                  ? "text-[#F5A623]"
                  : "text-[#8993A0] dark:text-slate-500"
              }`}
            >
              {item.value}
            </span>
          </div>
        ))}
      </div>

      <div className="pt-2">
        <Link
          href="/recommendations"
          className="w-full py-2.5 px-4 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold tracking-wide shadow-md transition-all flex items-center justify-center gap-1.5"
        >
          <span>View Improvement Plan</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>
    </div>
  );
}
