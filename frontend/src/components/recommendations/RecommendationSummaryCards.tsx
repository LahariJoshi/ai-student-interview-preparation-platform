"use client";

import React from "react";
import {
  Compass,
  Flame,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Code2,
  TrendingUp,
} from "lucide-react";
import { LearningSummaryCards } from "@/types/recommendations";

interface RecommendationSummaryCardsProps {
  summary?: LearningSummaryCards | null;
  isLoading?: boolean;
}

export default function RecommendationSummaryCards({
  summary,
  isLoading = false,
}: RecommendationSummaryCardsProps) {
  if (isLoading && !summary) {
    return (
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7 gap-3.5 animate-pulse">
        {[1, 2, 3, 4, 5, 6, 7].map((i) => (
          <div
            key={i}
            className="h-28 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-4"
          >
            <div className="h-3 w-20 bg-slate-200 dark:bg-slate-700 rounded mb-3" />
            <div className="h-7 w-12 bg-slate-200 dark:bg-slate-700 rounded" />
          </div>
        ))}
      </div>
    );
  }

  const s = summary ?? {
    total_recommended_topics: 0,
    high_priority_topics: 0,
    medium_priority_topics: 0,
    low_priority_topics: 0,
    topics_completed: 0,
    topics_in_progress: 0,
    topics_requiring_improvement: 0,
    recommended_practice_questions: 0,
    saved_recommendations_count: 0,
    dismissed_recommendations_count: 0,
    total_topics_tracked: 0,
    learning_progress_percentage: 0,
  };

  const cards = [
    {
      label: "Recommended Topics",
      value: String(s.total_recommended_topics),
      sub: `${s.saved_recommendations_count} saved`,
      icon: Compass,
      tone: "text-[#123E63] dark:text-sky-300 bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "High-Priority Topics",
      value: String(s.high_priority_topics),
      sub: `${s.medium_priority_topics} medium · ${s.low_priority_topics} low`,
      icon: Flame,
      tone: "text-rose-600 dark:text-rose-300 bg-rose-50 dark:bg-rose-500/15",
    },
    {
      label: "Topics Completed",
      value: String(s.topics_completed),
      sub: `of ${s.total_topics_tracked} tracked`,
      icon: CheckCircle2,
      tone: "text-emerald-600 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-500/15",
    },
    {
      label: "Topics In Progress",
      value: String(s.topics_in_progress),
      sub: "Active study tracks",
      icon: Clock,
      tone: "text-[#123E63] dark:text-sky-300 bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "Needs Improvement",
      value: String(s.topics_requiring_improvement),
      sub: "Below 70% threshold",
      icon: AlertTriangle,
      tone: "text-[#F5A623] bg-[#FFF6E8] dark:bg-amber-500/15",
    },
    {
      label: "Practice Questions",
      value: String(s.recommended_practice_questions),
      sub: "Targeted DB problems",
      icon: Code2,
      tone: "text-[#123E63] dark:text-sky-300 bg-[#F0F5FA] dark:bg-sky-500/15",
    },
    {
      label: "Learning Progress",
      value: `${s.learning_progress_percentage.toFixed(1)}%`,
      sub: "Mastery completion",
      icon: TrendingUp,
      tone: "text-emerald-600 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-500/15",
    },
  ];

  return (
    <section
      aria-label="Recommendation Summary Metrics"
      className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7 gap-3.5"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] p-4 shadow-card hover:shadow-card-hover transition-all flex flex-col justify-between min-h-[112px]"
          >
            <div className="flex items-start justify-between gap-2">
              <span className="text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 leading-tight">
                {card.label}
              </span>
              <span className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${card.tone}`}>
                <Icon className="w-3.5 h-3.5" />
              </span>
            </div>

            <div className="mt-2">
              <div className="text-2xl font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
                {card.value}
              </div>
              <div className="text-[10px] text-[#8993A0] dark:text-slate-400 mt-0.5 truncate">
                {card.sub}
              </div>
            </div>
          </div>
        );
      })}
    </section>
  );
}
