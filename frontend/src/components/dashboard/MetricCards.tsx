"use client";

import React from "react";
import { FileText, Code2, Mic, Award, TrendingUp } from "lucide-react";

export interface MetricData {
  atsScore: number | null;
  resumeQualityScore?: number | null;
  codingSolved: number;
  codingTotal: number;
  codingAttempted?: number;
  codingSolveRate?: number;
  codingAccuracy: number | null;
  interviewCount: number;
  interviewAvgScore: number | null;
  interviewTechnicalAvg?: number | null;
  interviewCommunicationAvg?: number | null;
  interviewVoiceFluencyAvg?: number | null;
  readinessScore: number;
  atsScoreDelta?: number | null;
  resumeQualityDelta?: number | null;
}

interface MetricCardsProps {
  data: MetricData;
  isLoading?: boolean;
}

export default function MetricCards({ data, isLoading }: MetricCardsProps) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 md:gap-5">
        {[1, 2, 3, 4].map((i) => (
          <div
            key={i}
            className="h-36 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-5 animate-pulse flex flex-col justify-between"
          >
            <div className="flex items-center justify-between">
              <div className="h-3.5 bg-slate-200 dark:bg-slate-700 rounded w-1/3" />
              <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-700" />
            </div>
            <div className="h-9 bg-slate-200 dark:bg-slate-700 rounded w-1/2" />
            <div className="h-3 bg-slate-200 dark:bg-slate-700 rounded w-3/4" />
          </div>
        ))}
      </div>
    );
  }

  const readinessPct = Math.min(100, Math.max(0, Math.round(data.readinessScore)));
  const codingProgressPct =
    data.codingTotal > 0 ? Math.min(100, Math.round((data.codingSolved / data.codingTotal) * 100)) : 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 md:gap-5">
      {/* CARD 1: ATS Resume Score (Deep Navy Signature Card) */}
      <div className="rounded-2xl bg-gradient-to-br from-[#123E63] to-[#09253F] text-white p-5 shadow-navy-card relative overflow-hidden flex flex-col justify-between min-h-[144px] border border-[#1B5685]/50 transition-all hover:-translate-y-0.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-slate-200 tracking-wider uppercase">
            ATS Resume Score
          </span>
          <div className="w-8 h-8 rounded-xl bg-white/10 flex items-center justify-center text-white backdrop-blur-sm border border-white/15">
            <FileText className="w-4 h-4 text-[#F5A623]" />
          </div>
        </div>

        <div className="my-1.5 flex items-baseline gap-2">
          <div className="text-3xl sm:text-4xl font-extrabold tracking-tight">
            {data.atsScore !== null ? `${Math.round(data.atsScore)}%` : "N/A"}
          </div>
          {data.atsScoreDelta !== null && data.atsScoreDelta !== undefined && (
            <span
              className={`text-[11px] font-bold px-1.5 py-0.5 rounded-md ${
                data.atsScoreDelta >= 0
                  ? "bg-emerald-400/20 text-emerald-200"
                  : "bg-rose-400/20 text-rose-200"
              }`}
            >
              {data.atsScoreDelta >= 0 ? "+" : ""}
              {data.atsScoreDelta.toFixed(1)}%
            </span>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] text-[#BCD3E6]">
          <div className="flex items-center gap-1.5 min-w-0 truncate">
            <TrendingUp className="w-3.5 h-3.5 text-[#F5A623] shrink-0" />
            <span className="truncate">
              {data.atsScore !== null
                ? data.atsScore >= 75
                  ? "Optimal match for target roles"
                  : "Needs keyword optimization"
                : "Run ATS match to calculate"}
            </span>
          </div>
          {data.resumeQualityScore !== null && data.resumeQualityScore !== undefined && (
            <span className="shrink-0 text-[10px] font-semibold text-[#F5A623] bg-white/10 px-2 py-0.5 rounded-full">
              Quality: {Math.round(data.resumeQualityScore)}%
            </span>
          )}
        </div>
      </div>

      {/* CARD 2: Coding Solved */}
      <div className="rounded-2xl bg-white dark:bg-[#111F31] text-[#202B38] dark:text-slate-100 p-5 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between min-h-[144px] hover:shadow-card-hover transition-all hover:-translate-y-0.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 tracking-wider uppercase">
            Coding Solved
          </span>
          <div className="w-8 h-8 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 flex items-center justify-center text-[#F5A623]">
            <Code2 className="w-4 h-4" />
          </div>
        </div>

        <div className="my-1.5">
          <div className="text-3xl sm:text-4xl font-extrabold tracking-tight text-[#202B38] dark:text-slate-100">
            {data.codingSolved}
            <span className="text-sm font-medium text-[#8993A0] dark:text-slate-400 ml-1.5">
              / {data.codingTotal > 0 ? data.codingTotal : "—"}
            </span>
          </div>
          <div className="w-full h-1.5 bg-[#F1F3F6] dark:bg-slate-800 rounded-full mt-2 overflow-hidden">
            <div
              className="h-full bg-[#F5A623] rounded-full transition-all duration-500"
              style={{ width: `${codingProgressPct}%` }}
            />
          </div>
        </div>

        <div
          className="flex items-center justify-between gap-2 text-[11px] text-[#8993A0] dark:text-slate-400"
          title={
            data.codingTotal > 0
              ? `${data.codingSolved}/${data.codingTotal} bank solved (${(
                  data.codingSolveRate ?? (data.codingSolved / data.codingTotal) * 100
                ).toFixed(1)}%)`
              : undefined
          }
        >
          <span className="truncate">
            Attempt Accuracy:{" "}
            {data.codingAccuracy !== null && data.codingAccuracy !== undefined
              ? `${Math.round(data.codingAccuracy)}%`
              : "N/A"}
          </span>
          <span className="text-[#123E63] dark:text-sky-300 font-semibold shrink-0">
            {data.codingAttempted ?? data.codingSolved} attempted
          </span>
        </div>
      </div>

      {/* CARD 3: Mock Interviews */}
      <div className="rounded-2xl bg-white dark:bg-[#111F31] text-[#202B38] dark:text-slate-100 p-5 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between min-h-[144px] hover:shadow-card-hover transition-all hover:-translate-y-0.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 tracking-wider uppercase">
            Mock Interviews
          </span>
          <div className="w-8 h-8 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 flex items-center justify-center text-[#F5A623]">
            <Mic className="w-4 h-4" />
          </div>
        </div>

        <div className="my-1.5">
          <div className="text-3xl sm:text-4xl font-extrabold tracking-tight text-[#202B38] dark:text-slate-100">
            {data.interviewCount}
            <span className="text-sm font-medium text-[#8993A0] dark:text-slate-400 ml-1.5">
              Sessions
            </span>
          </div>
          <div className="w-full h-1.5 bg-[#F1F3F6] dark:bg-slate-800 rounded-full mt-2 overflow-hidden">
            <div
              className="h-full bg-[#123E63] dark:bg-sky-400 rounded-full transition-all duration-500"
              style={{
                width: `${data.interviewAvgScore !== null ? Math.min(100, Math.round(data.interviewAvgScore)) : 0}%`,
              }}
            />
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] text-[#8993A0] dark:text-slate-400">
          <span className="truncate">
            Avg: {data.interviewAvgScore !== null ? `${Math.round(data.interviewAvgScore)}%` : "N/A"}
          </span>
          {data.interviewVoiceFluencyAvg !== null && data.interviewVoiceFluencyAvg !== undefined ? (
            <span className="text-[#123E63] dark:text-sky-300 font-semibold shrink-0">
              Voice: {Math.round(data.interviewVoiceFluencyAvg)}%
            </span>
          ) : data.interviewCommunicationAvg !== null && data.interviewCommunicationAvg !== undefined ? (
            <span className="text-[#123E63] dark:text-sky-300 font-semibold shrink-0">
              Comm: {Math.round(data.interviewCommunicationAvg)}%
            </span>
          ) : (
            <span className="text-[#123E63] dark:text-sky-300 font-semibold shrink-0">AI Speech &amp; Rubric</span>
          )}
        </div>
      </div>

      {/* CARD 4: Overall Readiness */}
      <div className="rounded-2xl bg-white dark:bg-[#111F31] text-[#202B38] dark:text-slate-100 p-5 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between min-h-[144px] hover:shadow-card-hover transition-all hover:-translate-y-0.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 tracking-wider uppercase">
            Overall Readiness
          </span>
          <div className="w-8 h-8 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 flex items-center justify-center text-[#F5A623]">
            <Award className="w-4 h-4" />
          </div>
        </div>

        <div className="my-1.5">
          <div className="flex items-baseline gap-1.5">
            <div className="text-3xl sm:text-4xl font-extrabold tracking-tight text-[#202B38] dark:text-slate-100">
              {readinessPct}%
            </div>
            <span className="text-xs font-semibold text-[#8993A0] dark:text-slate-400">
              ({data.readinessScore.toFixed(1)})
            </span>
          </div>
          <div className="w-full h-1.5 bg-[#F1F3F6] dark:bg-slate-800 rounded-full mt-2 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                readinessPct >= 75
                  ? "bg-emerald-500"
                  : readinessPct >= 50
                  ? "bg-[#F5A623]"
                  : "bg-[#123E63] dark:bg-sky-400"
              }`}
              style={{ width: `${readinessPct}%` }}
            />
          </div>
        </div>

        <div className="flex items-center justify-between text-[11px]">
          <span
            className={`font-semibold ${
              readinessPct >= 75
                ? "text-emerald-600 dark:text-emerald-400"
                : readinessPct >= 50
                ? "text-[#F5A623]"
                : "text-[#123E63] dark:text-sky-300"
            }`}
          >
            {data.readinessScore >= 75
              ? "Interview Ready"
              : data.readinessScore >= 50
              ? "Good Progress"
              : "Prep In Progress"}
          </span>
          <span className="text-[#8993A0] dark:text-slate-400">30/35/35 Weighted</span>
        </div>
      </div>
    </div>
  );
}
