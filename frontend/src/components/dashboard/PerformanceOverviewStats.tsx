"use client";

import React from "react";
import {
  Flame,
  CalendarCheck,
  Target,
  CheckCircle2,
  XCircle,
  Send,
  Trophy,
  TrendingUp,
  Clock,
  Activity,
} from "lucide-react";
import { MetricSummary } from "@/types/dashboard";

interface PerformanceOverviewStatsProps {
  metrics: MetricSummary | null;
  isLoading?: boolean;
}

function formatPracticeTime(seconds: number): string {
  if (!seconds || seconds <= 0) return "0m";
  const totalMins = Math.round(seconds / 60);
  if (totalMins < 60) return `${totalMins}m`;
  const hrs = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  return mins > 0 ? `${hrs}h ${mins}m` : `${hrs}h`;
}

export default function PerformanceOverviewStats({
  metrics,
  isLoading = false,
}: PerformanceOverviewStatsProps) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 md:gap-4">
        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((idx) => (
          <div
            key={idx}
            className="h-24 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-4 animate-pulse space-y-2"
          >
            <div className="h-3 bg-slate-200 dark:bg-slate-700 rounded w-1/2" />
            <div className="h-6 bg-slate-200 dark:bg-slate-700 rounded w-2/3" />
            <div className="h-2.5 bg-slate-200 dark:bg-slate-700 rounded w-3/4" />
          </div>
        ))}
      </div>
    );
  }

  const m = metrics;
  const totalAttempted = m?.total_questions_attempted ?? (m?.coding_attempted ?? 0);
  const totalSolved = m?.total_questions_solved ?? (m?.coding_solved ?? 0);
  const correctAns = m?.correct_answers ?? (m?.coding_accepted_submissions ?? 0);
  const incorrectAns = m?.incorrect_answers ?? (m?.coding_incorrect_submissions ?? 0);
  const accuracyPct = m?.accuracy_percentage ?? null;
  const successRate = m?.overall_success_rate ?? null;
  const totalSubs = m?.total_submissions ?? (m?.coding_total_submissions ?? 0);
  const avgScore = m?.average_score ?? null;
  const bestScore = m?.best_score ?? null;
  const currentStreak = m?.current_streak_days ?? 0;
  const longestStreak = m?.longest_streak_days ?? 0;
  const activeDays = m?.total_active_days ?? 0;
  const improvementPct = m?.performance_improvement_pct ?? null;
  const practiceSec = m?.practice_time_seconds ?? 0;
  const hasReliableTime = Boolean(m?.has_reliable_time_data);

  const cards = [
    {
      label: "Questions Attempted",
      value: `${totalAttempted}`,
      sub: `${m?.coding_attempted ?? 0} coding · ${m?.interview_questions_answered ?? 0} interview`,
      icon: Target,
      tone: "text-[#123E63] dark:text-sky-400",
      bg: "bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "Questions Solved",
      value: `${totalSolved}`,
      sub: `${m?.coding_solved ?? 0} coding · ${m?.interview_questions_passed ?? 0} interview ≥60%`,
      icon: CheckCircle2,
      tone: "text-emerald-600 dark:text-emerald-400",
      bg: "bg-emerald-50 dark:bg-emerald-500/15",
    },
    {
      label: "Correct / Incorrect",
      value: `${correctAns} / ${incorrectAns}`,
      sub: `Coding: ${m?.coding_accepted_submissions ?? 0} ok, ${m?.coding_incorrect_submissions ?? 0} err`,
      icon: XCircle,
      tone: "text-[#F5A623]",
      bg: "bg-[#FFF6E8] dark:bg-amber-500/15",
    },
    {
      label: "Answer Accuracy",
      value: accuracyPct !== null ? `${accuracyPct.toFixed(1)}%` : "N/A",
      sub:
        successRate !== null
          ? `Success rate: ${successRate.toFixed(1)}%`
          : "No evaluated attempts",
      icon: Activity,
      tone: "text-[#123E63] dark:text-sky-400",
      bg: "bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "Total Submissions",
      value: `${totalSubs}`,
      sub: `${m?.coding_total_submissions ?? 0} code · ${m?.ats_scans_count ?? 0} ATS · ${
        m?.resume_analyses_count ?? 0
      } resume`,
      icon: Send,
      tone: "text-[#123E63] dark:text-sky-400",
      bg: "bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "Average / Best Score",
      value: avgScore !== null ? `${avgScore.toFixed(1)}%` : "N/A",
      sub: bestScore !== null ? `Best: ${bestScore.toFixed(1)}%` : "Best: N/A",
      icon: Trophy,
      tone: "text-[#F5A623]",
      bg: "bg-[#FFF6E8] dark:bg-amber-500/15",
    },
    {
      label: "Current Streak",
      value: `${currentStreak}d`,
      sub: `Longest streak: ${longestStreak} day${longestStreak === 1 ? "" : "s"}`,
      icon: Flame,
      tone: currentStreak > 0 ? "text-orange-500" : "text-[#8993A0]",
      bg: currentStreak > 0 ? "bg-orange-50 dark:bg-orange-500/15" : "bg-slate-100 dark:bg-slate-800",
    },
    {
      label: "Active Practice Days",
      value: `${activeDays}`,
      sub: `All-time active: ${m?.all_time_active_days ?? activeDays} days`,
      icon: CalendarCheck,
      tone: "text-emerald-600 dark:text-emerald-400",
      bg: "bg-emerald-50 dark:bg-emerald-500/15",
    },
    {
      label: "Score Improvement",
      value:
        improvementPct !== null
          ? `${improvementPct >= 0 ? "+" : ""}${improvementPct.toFixed(1)}%`
          : "N/A",
      sub:
        m?.accuracy_improvement_pp !== null && m?.accuracy_improvement_pp !== undefined
          ? `Accuracy: ${m.accuracy_improvement_pp >= 0 ? "+" : ""}${m.accuracy_improvement_pp.toFixed(1)}pp`
          : "Needs prior period baseline",
      icon: TrendingUp,
      tone:
        improvementPct !== null
          ? improvementPct >= 0
            ? "text-emerald-600 dark:text-emerald-400"
            : "text-rose-600 dark:text-rose-400"
          : "text-[#8993A0]",
      bg: "bg-[#F0F5FA] dark:bg-slate-800",
    },
    {
      label: "Interview Practice Time",
      value: hasReliableTime ? formatPracticeTime(practiceSec) : "N/A",
      sub: hasReliableTime
        ? "Completed mock sessions"
        : "No completed timed sessions",
      icon: Clock,
      tone: "text-[#123E63] dark:text-sky-400",
      bg: "bg-[#F0F5FA] dark:bg-sky-500/15",
      title: m?.time_tracking_note,
    },
  ];

  return (
    <section aria-label="Detailed Performance Summary Metrics" className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 md:gap-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            title={card.title}
            className="rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-4 shadow-card hover:shadow-card-hover transition-all flex flex-col justify-between min-h-[104px]"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-bold text-[#8993A0] dark:text-slate-400 uppercase tracking-wider truncate">
                {card.label}
              </span>
              <div className={`w-7 h-7 rounded-lg ${card.bg} flex items-center justify-center shrink-0`}>
                <Icon className={`w-3.5 h-3.5 ${card.tone}`} />
              </div>
            </div>

            <div className="text-xl sm:text-2xl font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight my-1">
              {card.value}
            </div>

            <div className="text-[10px] text-[#8993A0] dark:text-slate-400 truncate">
              {card.sub}
            </div>
          </div>
        );
      })}
    </section>
  );
}
