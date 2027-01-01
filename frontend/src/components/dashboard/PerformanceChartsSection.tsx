"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  BarChart2,
  TrendingUp,
  Layers,
  Calendar,
  GitCompare,
  Code2,
  ArrowUpRight,
  ArrowDownRight,
  Minus,
} from "lucide-react";
import {
  ChartDomainScope,
  DailyPerformancePoint,
  WeeklyPerformancePoint,
  MonthlyPerformancePoint,
  DashboardTopicPerformance,
  DashboardDifficultyPerformance,
  LanguagePerformance,
  PerformanceComparison,
  ComparisonWindow,
  InterviewAnalytics,
} from "@/types/dashboard";

interface PerformanceChartsSectionProps {
  domainScope: ChartDomainScope;
  dailyData?: DailyPerformancePoint[];
  weeklyData?: WeeklyPerformancePoint[];
  monthlyData?: MonthlyPerformancePoint[];
  topicData?: DashboardTopicPerformance[];
  difficultyData?: DashboardDifficultyPerformance[];
  languageData?: LanguagePerformance[];
  comparison?: PerformanceComparison | null;
  interviewAnalytics?: InterviewAnalytics | null;
  isLoading?: boolean;
}

type TrendTab = "daily" | "accuracy" | "weekly" | "monthly";

function selectScopedCounts(
  pt: DailyPerformancePoint,
  scope: ChartDomainScope
): {
  attempts: number;
  correct: number;
  incorrect: number;
  accuracy: number | null;
  cumulativeAccuracy: number | null;
} {
  if (scope === "coding") {
    return {
      attempts: pt.coding_attempts,
      correct: pt.coding_correct,
      incorrect: pt.coding_incorrect,
      accuracy: pt.coding_accuracy,
      cumulativeAccuracy: pt.coding_cumulative_accuracy,
    };
  }
  if (scope === "interview") {
    return {
      attempts: pt.interview_attempts,
      correct: pt.interview_correct,
      incorrect: pt.interview_incorrect,
      accuracy: pt.interview_accuracy,
      cumulativeAccuracy: pt.interview_cumulative_accuracy,
    };
  }
  return {
    attempts: pt.attempts,
    correct: pt.correct,
    incorrect: pt.incorrect,
    accuracy: pt.accuracy,
    cumulativeAccuracy: pt.cumulative_accuracy,
  };
}

function selectWeeklyScoped(
  pt: WeeklyPerformancePoint,
  scope: ChartDomainScope
): { attempts: number; correct: number; incorrect: number; accuracy: number | null } {
  if (scope === "coding") {
    return {
      attempts: pt.coding_attempts,
      correct: pt.coding_correct,
      incorrect: pt.coding_incorrect,
      accuracy: pt.coding_accuracy,
    };
  }
  if (scope === "interview") {
    return {
      attempts: pt.interview_attempts,
      correct: pt.interview_correct,
      incorrect: pt.interview_incorrect,
      accuracy: pt.interview_accuracy,
    };
  }
  return {
    attempts: pt.attempts,
    correct: pt.correct,
    incorrect: pt.incorrect,
    accuracy: pt.accuracy,
  };
}

function selectMonthlyScoped(
  pt: MonthlyPerformancePoint,
  scope: ChartDomainScope
): { attempts: number; correct: number; incorrect: number; solved: number; accuracy: number | null } {
  if (scope === "coding") {
    return {
      attempts: pt.coding_attempts,
      correct: pt.coding_correct,
      incorrect: pt.coding_incorrect,
      solved: pt.coding_unique_solved,
      accuracy: pt.coding_accuracy,
    };
  }
  if (scope === "interview") {
    return {
      attempts: pt.interview_attempts,
      correct: pt.interview_correct,
      incorrect: pt.interview_incorrect,
      solved: pt.interview_correct,
      accuracy: pt.interview_accuracy,
    };
  }
  return {
    attempts: pt.attempts,
    correct: pt.correct,
    incorrect: pt.incorrect,
    solved: pt.unique_solved,
    accuracy: pt.accuracy,
  };
}

function niceMaxTick(maxVal: number): number {
  if (maxVal <= 4) return 4;
  if (maxVal <= 8) return 8;
  if (maxVal <= 10) return 10;
  const step = Math.ceil(maxVal / 4);
  return step * 4;
}

export default function PerformanceChartsSection({
  domainScope,
  dailyData = [],
  weeklyData = [],
  monthlyData = [],
  topicData = [],
  difficultyData = [],
  languageData = [],
  comparison,
  interviewAnalytics,
  isLoading = false,
}: PerformanceChartsSectionProps) {
  const [activeTrendTab, setActiveTrendTab] = useState<TrendTab>("daily");
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [topicSourceTab, setTopicSourceTab] = useState<"coding" | "interview">("coding");

  if (isLoading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-80 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-72 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]" />
          <div className="h-72 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]" />
        </div>
      </div>
    );
  }

  // Scope label
  const scopeLabel =
    domainScope === "coding"
      ? "Coding Submissions"
      : domainScope === "interview"
      ? "Interview Answers"
      : "Coding + Interview Answers";

  // -------------------------------------------------------------------------
  // A & B: Daily Performance & Accuracy Trend preparation
  // -------------------------------------------------------------------------
  const dailyScoped = dailyData.map((d) => ({
    raw: d,
    ...selectScopedCounts(d, domainScope),
  }));
  const maxDailyAttempts = Math.max(0, ...dailyScoped.map((d) => d.attempts));
  const dailyScaleMax = niceMaxTick(maxDailyAttempts);
  const dailyYTicks = [dailyScaleMax, (dailyScaleMax * 3) / 4, dailyScaleMax / 2, dailyScaleMax / 4, 0];
  const hasAnyDailyAttempts = dailyScoped.some((d) => d.attempts > 0);
  const hasAnyAccuracyPoints = dailyScoped.some((d) => d.accuracy !== null);

  // Accuracy SVG coordinates (viewBox 760 x 210)
  const svgW = 760;
  const svgH = 210;
  const padL = 38;
  const padR = 16;
  const padT = 16;
  const padB = 28;
  const plotW = svgW - padL - padR;
  const plotH = svgH - padT - padB;

  const toAccX = (i: number, len: number) =>
    len <= 1 ? padL + plotW / 2 : padL + (i / (len - 1)) * plotW;
  const toAccY = (pct: number) =>
    padT + plotH - (Math.max(0, Math.min(100, pct)) / 100) * plotH;

  // Build cumulative accuracy polyline segments (only where cumulativeAccuracy != null)
  const cumPoints = dailyScoped
    .map((d, i) =>
      d.cumulativeAccuracy !== null
        ? { x: toAccX(i, dailyScoped.length), y: toAccY(d.cumulativeAccuracy), val: d.cumulativeAccuracy, idx: i }
        : null
    )
    .filter(Boolean) as Array<{ x: number; y: number; val: number; idx: number }>;

  const cumLinePath = cumPoints
    .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");

  const dailyAccPoints = dailyScoped
    .map((d, i) =>
      d.accuracy !== null
        ? { x: toAccX(i, dailyScoped.length), y: toAccY(d.accuracy), val: d.accuracy, idx: i }
        : null
    )
    .filter(Boolean) as Array<{ x: number; y: number; val: number; idx: number }>;

  const dailyAccPath = dailyAccPoints
    .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");

  // -------------------------------------------------------------------------
  // C: Weekly Performance preparation
  // -------------------------------------------------------------------------
  const weeklyScoped = weeklyData.map((w) => ({
    raw: w,
    ...selectWeeklyScoped(w, domainScope),
  }));
  const maxWeeklyAtt = Math.max(0, ...weeklyScoped.map((w) => w.attempts));
  const weeklyScaleMax = niceMaxTick(maxWeeklyAtt);
  const hasAnyWeekly = weeklyScoped.some((w) => w.attempts > 0);

  // -------------------------------------------------------------------------
  // D: Monthly Performance preparation
  // -------------------------------------------------------------------------
  const monthlyScoped = monthlyData.map((m) => ({
    raw: m,
    ...selectMonthlyScoped(m, domainScope),
  }));
  const maxMonthlyAtt = Math.max(0, ...monthlyScoped.map((m) => m.attempts));
  const monthlyScaleMax = niceMaxTick(maxMonthlyAtt);
  const hasAnyMonthly = monthlyScoped.some((m) => m.attempts > 0);

  // -------------------------------------------------------------------------
  // E & F: Topics & Difficulties
  // -------------------------------------------------------------------------
  const codingTopics = topicData;
  const interviewTopics = interviewAnalytics?.topic_breakdown || [];
  const activeTopics = topicSourceTab === "coding" ? codingTopics : interviewTopics;

  const comparisonList: ComparisonWindow[] = comparison
    ? [comparison.period_comparison, comparison.week_over_week, comparison.month_over_month]
    : [];

  return (
    <div className="space-y-6">
      {/* =================================================================== */}
      {/* 1. TIME-SERIES CHARTS PANEL (Daily / Accuracy Trend / Weekly / Monthly) */}
      {/* =================================================================== */}
      <section className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-5">
          <div>
            <h3 className="text-base sm:text-lg font-bold text-[#202B38] dark:text-slate-100">
              Performance Trends &amp; Accuracy Analytics
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Scope: <strong className="text-[#202B38] dark:text-slate-200">{scopeLabel}</strong> · Chronologically ordered with zero-activity gaps preserved
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] self-start lg:self-auto">
            {(
              [
                { id: "daily", label: "Daily Activity", icon: BarChart2 },
                { id: "accuracy", label: "Accuracy Trend", icon: TrendingUp },
                { id: "weekly", label: "Weekly", icon: Calendar },
                { id: "monthly", label: "Monthly", icon: Layers },
              ] as Array<{ id: TrendTab; label: string; icon: React.ElementType }>
            ).map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setActiveTrendTab(tab.id);
                    setHoveredIdx(null);
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                    activeTrendTab === tab.id
                      ? "bg-[#123E63] text-white shadow-xs"
                      : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* TAB A: DAILY PERFORMANCE GRAPH */}
        {activeTrendTab === "daily" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <div className="flex items-center gap-4 text-[#8993A0] dark:text-slate-400">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#123E63] dark:bg-sky-400" />
                  Total Attempts
                </span>
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                  <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500" />
                  Correct
                </span>
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                  <span className="w-2.5 h-2.5 rounded-sm bg-rose-500" />
                  Incorrect
                </span>
              </div>
              {hoveredIdx !== null && dailyScoped[hoveredIdx] && (
                <div className="px-3 py-1 rounded-lg bg-[#09253F] text-white text-[11px] font-semibold">
                  {dailyScoped[hoveredIdx].raw.date}: {dailyScoped[hoveredIdx].attempts} attempts ·{" "}
                  {dailyScoped[hoveredIdx].correct} correct · {dailyScoped[hoveredIdx].incorrect} incorrect
                  {dailyScoped[hoveredIdx].accuracy !== null
                    ? ` · ${dailyScoped[hoveredIdx].accuracy}% accuracy`
                    : ""}
                </div>
              )}
            </div>

            {dailyScoped.length === 0 ? (
              <div className="h-52 flex items-center justify-center text-xs text-[#8993A0]">
                No dates in selected window.
              </div>
            ) : (
              <div className="flex items-start pt-2">
                <div className="flex flex-col justify-between h-52 pb-6 pr-2.5 text-[10px] text-[#8993A0] dark:text-slate-400 text-right min-w-[28px] select-none">
                  {dailyYTicks.map((t, i) => (
                    <span key={i}>{Number.isInteger(t) ? t : t.toFixed(1)}</span>
                  ))}
                </div>

                <div className="relative flex-1 h-52 pb-6 flex items-end">
                  {/* Horizontal grid */}
                  <div className="absolute inset-x-0 top-0 bottom-6 flex flex-col justify-between pointer-events-none">
                    {dailyYTicks.map((t, i) => (
                      <div
                        key={i}
                        className={`w-full border-b ${
                          t === 0
                            ? "border-[#CBD5E1] dark:border-slate-600"
                            : "border-[#E5E9EF] dark:border-[#1E324B]"
                        }`}
                      />
                    ))}
                  </div>

                  {/* Daily Columns */}
                  <div className="relative z-10 w-full h-full flex items-end gap-[2px]">
                    {dailyScoped.map((d, idx) => {
                      const attH = dailyScaleMax > 0 ? (d.attempts / dailyScaleMax) * 100 : 0;
                      const corH = dailyScaleMax > 0 ? (d.correct / dailyScaleMax) * 100 : 0;
                      const incH = dailyScaleMax > 0 ? (d.incorrect / dailyScaleMax) * 100 : 0;
                      const showLabel =
                        dailyScoped.length <= 14 ||
                        idx === 0 ||
                        idx === dailyScoped.length - 1 ||
                        idx % Math.ceil(dailyScoped.length / 8) === 0;
                      const isHov = hoveredIdx === idx;

                      return (
                        <div
                          key={d.raw.date}
                          onMouseEnter={() => setHoveredIdx(idx)}
                          onMouseLeave={() => setHoveredIdx(null)}
                          className={`relative flex-1 h-full flex items-end justify-center gap-[1px] cursor-pointer rounded-t transition ${
                            isHov ? "bg-[#F0F5FA]/70 dark:bg-slate-800/50" : ""
                          }`}
                          title={`${d.raw.date}: ${d.attempts} attempts (${d.correct} correct, ${d.incorrect} incorrect)`}
                        >
                          <div
                            style={{ height: `${attH > 0 ? Math.max(attH, 3) : 0}%` }}
                            className="w-1/3 max-w-[10px] bg-[#123E63] dark:bg-sky-400 rounded-t-xs transition-all"
                          />
                          <div
                            style={{ height: `${corH > 0 ? Math.max(corH, 3) : 0}%` }}
                            className="w-1/3 max-w-[10px] bg-emerald-500 rounded-t-xs transition-all"
                          />
                          <div
                            style={{ height: `${incH > 0 ? Math.max(incH, 3) : 0}%` }}
                            className="w-1/3 max-w-[10px] bg-rose-500 rounded-t-xs transition-all"
                          />
                          {showLabel && (
                            <span className="absolute -bottom-5 text-[9px] font-medium text-[#8993A0] dark:text-slate-400 whitespace-nowrap">
                              {d.raw.label}
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {!hasAnyDailyAttempts && (
              <p className="text-center text-xs text-[#8993A0] dark:text-slate-400 pt-2">
                No evaluated attempts recorded in this date window. Every day accurately reflects 0 attempts.
              </p>
            )}
          </div>
        )}

        {/* TAB B: ACCURACY TREND GRAPH */}
        {activeTrendTab === "accuracy" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <div className="flex flex-wrap items-center gap-4 text-[#8993A0] dark:text-slate-400">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                  <span className="w-3 h-0.5 bg-[#123E63] dark:bg-sky-400 inline-block" />
                  Cumulative Accuracy (%)
                </span>
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#F5A623] inline-block" />
                  Daily Accuracy (%) (active days only)
                </span>
              </div>
              {hoveredIdx !== null && dailyScoped[hoveredIdx] && (
                <div className="px-3 py-1 rounded-lg bg-[#09253F] text-white text-[11px] font-semibold">
                  {dailyScoped[hoveredIdx].raw.date}: Daily{" "}
                  {dailyScoped[hoveredIdx].accuracy !== null
                    ? `${dailyScoped[hoveredIdx].accuracy}%`
                    : "No attempts"}{" "}
                  · Cumulative{" "}
                  {dailyScoped[hoveredIdx].cumulativeAccuracy !== null
                    ? `${dailyScoped[hoveredIdx].cumulativeAccuracy}%`
                    : "N/A"}
                </div>
              )}
            </div>

            {!hasAnyAccuracyPoints ? (
              <div className="h-52 flex flex-col items-center justify-center text-center text-xs text-[#8993A0] dark:text-slate-400 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
                <p className="font-semibold text-[#202B38] dark:text-slate-200">
                  Insufficient Accuracy Data in Window
                </p>
                <p className="mt-1">
                  Zero evaluated attempts recorded in this range. Accuracy requires at least 1 evaluated attempt (no division by zero).
                </p>
              </div>
            ) : (
              <div className="w-full overflow-x-auto">
                <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full min-w-[540px] h-56 overflow-visible">
                  {[100, 75, 50, 25, 0].map((tick) => {
                    const y = toAccY(tick);
                    return (
                      <g key={tick}>
                        <line
                          x1={padL}
                          y1={y}
                          x2={svgW - padR}
                          y2={y}
                          stroke="currentColor"
                          className={tick === 0 ? "text-slate-400 dark:text-slate-600" : "text-[#E5E9EF] dark:text-[#1E324B]"}
                          strokeDasharray={tick === 0 ? undefined : "3 3"}
                        />
                        <text
                          x={padL - 8}
                          y={y + 3}
                          textAnchor="end"
                          className="fill-[#8993A0] text-[10px]"
                        >
                          {tick}%
                        </text>
                      </g>
                    );
                  })}

                  {/* Cumulative accuracy solid line */}
                  {cumLinePath && (
                    <path
                      d={cumLinePath}
                      fill="none"
                      stroke="currentColor"
                      className="text-[#123E63] dark:text-sky-400"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  )}

                  {/* Daily accuracy dashed line + points */}
                  {dailyAccPath && (
                    <path
                      d={dailyAccPath}
                      fill="none"
                      stroke="#F5A623"
                      strokeWidth="2"
                      strokeDasharray="4 3"
                    />
                  )}
                  {dailyAccPoints.map((pt) => (
                    <g key={pt.idx}>
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r={hoveredIdx === pt.idx ? 6 : 4}
                        fill="#F5A623"
                        stroke="#FFFFFF"
                        strokeWidth="1.5"
                        className="cursor-pointer transition-all"
                        onMouseEnter={() => setHoveredIdx(pt.idx)}
                        onMouseLeave={() => setHoveredIdx(null)}
                      />
                    </g>
                  ))}

                  {/* X-axis sparse labels */}
                  {dailyScoped.map((d, idx) => {
                    const show =
                      dailyScoped.length <= 12 ||
                      idx === 0 ||
                      idx === dailyScoped.length - 1 ||
                      idx % Math.ceil(dailyScoped.length / 7) === 0;
                    if (!show) return null;
                    return (
                      <text
                        key={d.raw.date}
                        x={toAccX(idx, dailyScoped.length)}
                        y={svgH - 6}
                        textAnchor="middle"
                        className="fill-[#8993A0] text-[9px]"
                      >
                        {d.raw.label}
                      </text>
                    );
                  })}
                </svg>
              </div>
            )}
          </div>
        )}

        {/* TAB C: WEEKLY PERFORMANCE GRAPH */}
        {activeTrendTab === "weekly" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="text-[#8993A0] dark:text-slate-400">
                Strict Monday–Sunday ISO week boundaries (no overlapping records)
              </span>
              {hoveredIdx !== null && weeklyScoped[hoveredIdx] && (
                <div className="px-3 py-1 rounded-lg bg-[#09253F] text-white text-[11px] font-semibold">
                  {weeklyScoped[hoveredIdx].raw.label}: {weeklyScoped[hoveredIdx].attempts} attempts ·{" "}
                  {weeklyScoped[hoveredIdx].correct} correct ·{" "}
                  {weeklyScoped[hoveredIdx].accuracy !== null
                    ? `${weeklyScoped[hoveredIdx].accuracy}% accuracy`
                    : "No attempts"}{" "}
                  · {weeklyScoped[hoveredIdx].raw.active_days} active day(s)
                </div>
              )}
            </div>

            <div className="flex items-start pt-6">
              <div className="flex flex-col justify-between h-52 pb-6 pr-2.5 text-[10px] text-[#8993A0] dark:text-slate-400 text-right min-w-[28px]">
                {[weeklyScaleMax, (weeklyScaleMax * 3) / 4, weeklyScaleMax / 2, weeklyScaleMax / 4, 0].map(
                  (t, i) => (
                    <span key={i}>{Number.isInteger(t) ? t : t.toFixed(1)}</span>
                  )
                )}
              </div>

              <div className="relative flex-1 h-52 pb-6 flex items-end">
                <div className="absolute inset-x-0 top-0 bottom-6 flex flex-col justify-between pointer-events-none">
                  {[4, 3, 2, 1, 0].map((t) => (
                    <div
                      key={t}
                      className={`w-full border-b ${
                        t === 0
                          ? "border-[#CBD5E1] dark:border-slate-600"
                          : "border-[#E5E9EF] dark:border-[#1E324B]"
                      }`}
                    />
                  ))}
                </div>

                <div className="relative z-10 w-full h-full flex items-end justify-between gap-2 px-2">
                  {weeklyScoped.map((w, idx) => {
                    const attH = weeklyScaleMax > 0 ? (w.attempts / weeklyScaleMax) * 100 : 0;
                    const corH = weeklyScaleMax > 0 ? (w.correct / weeklyScaleMax) * 100 : 0;
                    return (
                      <div
                        key={w.raw.week_start}
                        onMouseEnter={() => setHoveredIdx(idx)}
                        onMouseLeave={() => setHoveredIdx(null)}
                        className="relative flex-1 h-full flex flex-col items-center justify-end cursor-pointer group"
                      >
                        {w.accuracy !== null && (
                          <span className="absolute -top-5 text-[9px] font-bold px-1.5 py-0.5 rounded bg-[#FFF6E8] dark:bg-amber-500/15 text-[#D97706] dark:text-amber-300 whitespace-nowrap">
                            {w.accuracy}%
                          </span>
                        )}
                        <div className="flex items-end gap-1 h-full w-full justify-center">
                          <div
                            style={{ height: `${attH > 0 ? Math.max(attH, 4) : 0}%` }}
                            className="w-3 sm:w-4 bg-[#123E63] dark:bg-sky-400 rounded-t-sm transition-all"
                          />
                          <div
                            style={{ height: `${corH > 0 ? Math.max(corH, 4) : 0}%` }}
                            className="w-3 sm:w-4 bg-emerald-500 rounded-t-sm transition-all"
                          />
                        </div>
                        <span className="absolute -bottom-5 text-[9px] font-semibold text-[#8993A0] dark:text-slate-400 whitespace-nowrap">
                          {w.raw.short_label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>

            {!hasAnyWeekly && (
              <p className="text-center text-xs text-[#8993A0] dark:text-slate-400 pt-2">
                No weekly attempts recorded in this range.
              </p>
            )}
          </div>
        )}

        {/* TAB D: MONTHLY PERFORMANCE GRAPH */}
        {activeTrendTab === "monthly" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="text-[#8993A0] dark:text-slate-400">
                Grouped strictly by calendar month &amp; year (Attempts, Correct, Unique Solved, Accuracy)
              </span>
              {hoveredIdx !== null && monthlyScoped[hoveredIdx] && (
                <div className="px-3 py-1 rounded-lg bg-[#09253F] text-white text-[11px] font-semibold">
                  {monthlyScoped[hoveredIdx].raw.label}: {monthlyScoped[hoveredIdx].attempts} attempts ·{" "}
                  {monthlyScoped[hoveredIdx].solved} solved ·{" "}
                  {monthlyScoped[hoveredIdx].accuracy !== null
                    ? `${monthlyScoped[hoveredIdx].accuracy}% accuracy`
                    : "No attempts"}
                </div>
              )}
            </div>

            <div className="flex items-start pt-6">
              <div className="flex flex-col justify-between h-52 pb-6 pr-2.5 text-[10px] text-[#8993A0] dark:text-slate-400 text-right min-w-[28px]">
                {[monthlyScaleMax, (monthlyScaleMax * 3) / 4, monthlyScaleMax / 2, monthlyScaleMax / 4, 0].map(
                  (t, i) => (
                    <span key={i}>{Number.isInteger(t) ? t : t.toFixed(1)}</span>
                  )
                )}
              </div>

              <div className="relative flex-1 h-52 pb-6 flex items-end">
                <div className="absolute inset-x-0 top-0 bottom-6 flex flex-col justify-between pointer-events-none">
                  {[4, 3, 2, 1, 0].map((t) => (
                    <div
                      key={t}
                      className={`w-full border-b ${
                        t === 0
                          ? "border-[#CBD5E1] dark:border-slate-600"
                          : "border-[#E5E9EF] dark:border-[#1E324B]"
                      }`}
                    />
                  ))}
                </div>

                <div className="relative z-10 w-full h-full flex items-end justify-around gap-3 px-2">
                  {monthlyScoped.map((m, idx) => {
                    const attH = monthlyScaleMax > 0 ? (m.attempts / monthlyScaleMax) * 100 : 0;
                    const corH = monthlyScaleMax > 0 ? (m.correct / monthlyScaleMax) * 100 : 0;
                    const solH = monthlyScaleMax > 0 ? (m.solved / monthlyScaleMax) * 100 : 0;
                    return (
                      <div
                        key={m.raw.month_key}
                        onMouseEnter={() => setHoveredIdx(idx)}
                        onMouseLeave={() => setHoveredIdx(null)}
                        className="relative flex-1 max-w-[90px] h-full flex flex-col items-center justify-end cursor-pointer"
                      >
                        {m.accuracy !== null && (
                          <span className="absolute -top-5 text-[9px] font-bold px-1.5 py-0.5 rounded bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 whitespace-nowrap">
                            {m.accuracy}%
                          </span>
                        )}
                        <div className="flex items-end gap-1 h-full w-full justify-center">
                          <div
                            style={{ height: `${attH > 0 ? Math.max(attH, 4) : 0}%` }}
                            className="w-3 bg-[#123E63] dark:bg-sky-400 rounded-t-sm"
                            title={`Attempts: ${m.attempts}`}
                          />
                          <div
                            style={{ height: `${corH > 0 ? Math.max(corH, 4) : 0}%` }}
                            className="w-3 bg-emerald-500 rounded-t-sm"
                            title={`Correct: ${m.correct}`}
                          />
                          <div
                            style={{ height: `${solH > 0 ? Math.max(solH, 4) : 0}%` }}
                            className="w-3 bg-[#F5A623] rounded-t-sm"
                            title={`Solved: ${m.solved}`}
                          />
                        </div>
                        <span className="absolute -bottom-5 text-[9px] font-semibold text-[#8993A0] dark:text-slate-400 whitespace-nowrap">
                          {m.raw.label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>

            {!hasAnyMonthly && (
              <p className="text-center text-xs text-[#8993A0] dark:text-slate-400 pt-2">
                No monthly activity recorded in this range.
              </p>
            )}
          </div>
        )}
      </section>

      {/* =================================================================== */}
      {/* 2. TOPIC-WISE & DIFFICULTY-WISE PERFORMANCE                         */}
      {/* =================================================================== */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* E. Topic-Wise Performance (7 cols) */}
        <section className="lg:col-span-7 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Topic-Wise Performance
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Accuracy, attempted/solved counts, and proficiency from database topics
              </p>
            </div>

            <div className="inline-flex items-center bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] self-start">
              <button
                type="button"
                onClick={() => setTopicSourceTab("coding")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition ${
                  topicSourceTab === "coding"
                    ? "bg-[#123E63] text-white"
                    : "text-[#8993A0] dark:text-slate-400"
                }`}
              >
                Coding ({codingTopics.length})
              </button>
              <button
                type="button"
                onClick={() => setTopicSourceTab("interview")}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition ${
                  topicSourceTab === "interview"
                    ? "bg-[#123E63] text-white"
                    : "text-[#8993A0] dark:text-slate-400"
                }`}
              >
                Interview ({interviewTopics.length})
              </button>
            </div>
          </div>

          {activeTopics.length === 0 ? (
            <div className="py-12 text-center text-xs text-[#8993A0] dark:text-slate-400 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
              No {topicSourceTab} topic evaluations recorded in this period yet.
            </div>
          ) : (
            <div className="space-y-3 max-h-[340px] overflow-y-auto pr-1">
              {activeTopics.map((t) => {
                const acc = t.accuracy_percentage ?? 0;
                const barColor =
                  t.strength_status === "strong"
                    ? "bg-emerald-500"
                    : t.strength_status === "weak"
                    ? "bg-[#F5A623]"
                    : "bg-[#123E63] dark:bg-sky-400";
                return (
                  <div
                    key={`${t.source}-${t.topic}`}
                    className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2">
                        {t.source === "coding" ? (
                          <Link
                            href={`/coding?topic=${encodeURIComponent(t.topic)}`}
                            className="font-bold text-[#202B38] dark:text-slate-100 hover:text-[#123E63] dark:hover:text-sky-300"
                          >
                            {t.topic}
                          </Link>
                        ) : (
                          <span className="font-bold text-[#202B38] dark:text-slate-100">{t.topic}</span>
                        )}
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            t.strength_status === "strong"
                              ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : t.strength_status === "weak"
                              ? "bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300"
                              : "bg-slate-200/70 dark:bg-slate-800 text-[#202B38] dark:text-slate-300"
                          }`}
                        >
                          {t.proficiency_level}
                        </span>
                      </div>
                      <span className="font-extrabold text-[#202B38] dark:text-slate-100">
                        {t.accuracy_percentage !== null ? `${t.accuracy_percentage.toFixed(1)}%` : "N/A"} acc
                      </span>
                    </div>

                    <div className="w-full h-2 bg-white dark:bg-slate-800 rounded-full overflow-hidden border border-[#E5E9EF] dark:border-[#1E324B]">
                      <div
                        className={`h-full ${barColor} rounded-full transition-all duration-500`}
                        style={{ width: `${Math.min(100, Math.max(0, acc))}%` }}
                      />
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#8993A0] dark:text-slate-400">
                      <span>
                        Questions: {t.questions_solved}/{t.questions_attempted} solved
                      </span>
                      <span>
                        Attempts: {t.total_attempts} ({t.correct_answers} correct, {t.incorrect_answers} incorrect)
                      </span>
                      <span>
                        Avg Score: {t.average_score !== null ? `${t.average_score.toFixed(1)}%` : "N/A"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* F. Difficulty-Wise & Language Performance (5 cols) */}
        <section className="lg:col-span-5 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between space-y-5">
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Difficulty &amp; Language Breakdown
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Accuracy, attempts, and bank completion across Easy, Medium &amp; Hard tiers
            </p>
          </div>

          <div className="space-y-3">
            {difficultyData.map((d) => {
              const acc = d.accuracy_percentage ?? 0;
              const badgeColor =
                d.difficulty === "Easy"
                  ? "text-emerald-600 dark:text-emerald-400"
                  : d.difficulty === "Medium"
                  ? "text-[#F5A623]"
                  : "text-rose-600 dark:text-rose-400";
              const barColor =
                d.difficulty === "Easy"
                  ? "bg-emerald-500"
                  : d.difficulty === "Medium"
                  ? "bg-[#F5A623]"
                  : "bg-rose-500";
              return (
                <div
                  key={d.difficulty}
                  className="p-3.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className={`font-extrabold ${badgeColor}`}>{d.difficulty}</span>
                    <span className="font-bold text-[#202B38] dark:text-slate-100">
                      {d.accuracy_percentage !== null ? `${d.accuracy_percentage.toFixed(1)}% accuracy` : "No attempts"}
                    </span>
                  </div>

                  <div className="w-full h-2 bg-white dark:bg-slate-800 rounded-full overflow-hidden border border-[#E5E9EF] dark:border-[#1E324B]">
                    <div
                      className={`h-full ${barColor} rounded-full transition-all duration-500`}
                      style={{ width: `${Math.min(100, Math.max(0, acc))}%` }}
                    />
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-[#8993A0] dark:text-slate-400">
                    <span>
                      Solved: <strong className="text-[#202B38] dark:text-slate-200">{d.questions_solved}</strong> /{" "}
                      {d.total_available} bank ({d.questions_attempted} attempted)
                    </span>
                    <span>
                      {d.correct_answers}/{d.total_attempts} subs ok · Avg{" "}
                      {d.average_score !== null ? `${d.average_score.toFixed(0)}%` : "N/A"}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Language Pills */}
          {languageData.length > 0 && (
            <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] space-y-2">
              <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#202B38] dark:text-slate-200 uppercase tracking-wider">
                <Code2 className="w-3.5 h-3.5 text-[#123E63] dark:text-sky-400" />
                <span>Language Pass Rates</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {languageData.map((lang) => (
                  <div
                    key={lang.language}
                    className="px-3 py-1.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[11px]"
                  >
                    <span className="font-mono font-bold uppercase text-[#123E63] dark:text-sky-300">
                      {lang.language}
                    </span>
                    <span className="text-[#8993A0] dark:text-slate-400 ml-1.5">
                      {lang.accepted_count}/{lang.submissions_count} (
                      {lang.pass_rate_pct !== null ? `${lang.pass_rate_pct.toFixed(0)}%` : "N/A"})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* =================================================================== */}
      {/* 3. G. PERIOD-OVER-PERIOD PERFORMANCE COMPARISON                     */}
      {/* =================================================================== */}
      {comparisonList.length > 0 && (
        <section className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-4">
          <div className="flex items-center gap-2">
            <GitCompare className="w-4 h-4 text-[#123E63] dark:text-sky-400" />
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Historical Performance Comparison
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Current vs previous periods for accuracy, attempts, and practice consistency
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {comparisonList.map((cw) => {
              const TrendIcon =
                cw.trend === "improved"
                  ? ArrowUpRight
                  : cw.trend === "declined"
                  ? ArrowDownRight
                  : Minus;
              const trendStyle =
                cw.trend === "improved"
                  ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30"
                  : cw.trend === "declined"
                  ? "bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-500/30"
                  : "bg-slate-100 dark:bg-slate-800 text-[#8993A0] dark:text-slate-300 border-[#E5E9EF] dark:border-[#1E324B]";

              return (
                <div
                  key={cw.id}
                  className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#202B38] dark:text-slate-100">
                      {cw.label}
                    </span>
                    <span
                      className={`inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-[10px] font-bold border ${trendStyle}`}
                    >
                      <TrendIcon className="w-3 h-3" />
                      <span className="capitalize">
                        {cw.trend === "insufficient_data" ? "Low Baseline" : cw.trend}
                      </span>
                    </span>
                  </div>

                  <div className="text-[10px] text-[#8993A0] dark:text-slate-400">
                    {cw.current_label} vs {cw.previous_label}
                  </div>

                  <div className="grid grid-cols-3 gap-2 pt-1 text-xs">
                    <div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">Accuracy</div>
                      <div className="font-extrabold text-[#202B38] dark:text-slate-100">
                        {cw.current_accuracy !== null ? `${cw.current_accuracy}%` : "N/A"}
                      </div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">
                        {cw.accuracy_delta_pp !== null
                          ? `${cw.accuracy_delta_pp >= 0 ? "+" : ""}${cw.accuracy_delta_pp}pp`
                          : `Prev: ${cw.previous_accuracy !== null ? `${cw.previous_accuracy}%` : "N/A"}`}
                      </div>
                    </div>

                    <div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">Attempts</div>
                      <div className="font-extrabold text-[#202B38] dark:text-slate-100">
                        {cw.current_attempts}
                      </div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">
                        Prev: {cw.previous_attempts}
                      </div>
                    </div>

                    <div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">Active Days</div>
                      <div className="font-extrabold text-[#202B38] dark:text-slate-100">
                        {cw.current_active_days}d
                      </div>
                      <div className="text-[10px] text-[#8993A0] dark:text-slate-400">
                        Prev: {cw.previous_active_days}d
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
