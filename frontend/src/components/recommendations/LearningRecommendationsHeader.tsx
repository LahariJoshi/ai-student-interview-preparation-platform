"use client";

import React from "react";
import Link from "next/link";
import {
  Sparkles,
  RefreshCw,
  BarChart2,
  Code2,
  Clock,
  Award,
  Target,
} from "lucide-react";
import { RecommendationHeader } from "@/types/recommendations";

interface LearningRecommendationsHeaderProps {
  header?: RecommendationHeader | null;
  isLoading?: boolean;
  onRefresh: () => void;
}

export default function LearningRecommendationsHeader({
  header,
  isLoading = false,
  onRefresh,
}: LearningRecommendationsHeaderProps) {
  if (isLoading && !header) {
    return (
      <div className="rounded-2xl bg-gradient-to-br from-[#123E63] to-[#09253F] p-6 sm:p-7 text-white shadow-navy-card animate-pulse space-y-4">
        <div className="h-5 w-44 bg-white/15 rounded-full" />
        <div className="h-8 w-80 max-w-full bg-white/20 rounded-lg" />
        <div className="h-4 w-full max-w-2xl bg-white/10 rounded" />
        <div className="h-3 w-full bg-white/10 rounded-full" />
      </div>
    );
  }

  const level = header?.learning_level || "Beginner";
  const progressPct = Math.min(
    100,
    Math.max(0, Number(header?.overall_learning_progress_pct ?? 0))
  );
  const priorities = header?.top_priorities || [];

  let updatedLabel = "Just now";
  if (header?.last_updated_at) {
    try {
      updatedLabel = new Date(header.last_updated_at).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      updatedLabel = header.last_updated_at;
    }
  }

  return (
    <section className="rounded-2xl bg-gradient-to-br from-[#123E63] via-[#0F3557] to-[#09253F] text-white p-5 sm:p-7 shadow-navy-card border border-[#1B5685]/60 relative overflow-hidden">
      <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-5">
        <div className="space-y-3 max-w-3xl">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-[11px] font-bold tracking-wide text-[#F5A623]">
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI-Powered Learning Engine</span>
            </span>

            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-400/15 border border-emerald-400/30 text-[11px] font-bold text-emerald-200">
              <Award className="w-3.5 h-3.5" />
              <span>Current Level: {level}</span>
            </span>

            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-[11px] text-[#BCD3E6]">
              <Clock className="w-3 h-3" />
              <span>Updated: {updatedLabel}</span>
            </span>
          </div>

          <div>
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
              {header?.welcome_heading || "Personalized Learning Recommendations"}
            </h2>
            <p className="text-xs sm:text-sm text-[#BCD3E6] mt-1 leading-relaxed">
              {header?.learning_level_basis ||
                "Targeted topics, prerequisite roadmap, and practice problems derived directly from your coding, interview, and ATS records."}
            </p>
          </div>

          {priorities.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#F5A623] inline-flex items-center gap-1">
                <Target className="w-3.5 h-3.5" />
                <span>Top Priorities:</span>
              </span>
              {priorities.map((p, idx) => (
                <span
                  key={idx}
                  className="px-2.5 py-1 rounded-lg bg-white/10 border border-white/10 text-[11px] font-semibold text-white"
                >
                  {idx + 1}. {p}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Right Actions & Progress Meter */}
        <div className="flex flex-col items-stretch lg:items-end justify-between gap-3 shrink-0 lg:min-w-[290px]">
          <div className="flex flex-wrap items-center gap-2 lg:justify-end">
            <button
              type="button"
              onClick={onRefresh}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-xs font-bold text-white transition disabled:opacity-50 whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>

            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-xs font-bold text-white transition whitespace-nowrap"
            >
              <BarChart2 className="w-3.5 h-3.5 text-[#F5A623]" />
              <span>Performance</span>
            </Link>

            <Link
              href="/coding"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold shadow-sm transition whitespace-nowrap"
            >
              <Code2 className="w-3.5 h-3.5" />
              <span>Practice Bank</span>
            </Link>
          </div>

          <div className="w-full bg-white/10 border border-white/15 rounded-xl p-3.5 backdrop-blur-sm">
            <div className="flex items-center justify-between text-xs mb-1.5">
              <span className="text-[#BCD3E6] font-semibold">Overall Learning Progress</span>
              <span className="font-extrabold text-white">{progressPct.toFixed(1)}%</span>
            </div>
            <div className="w-full h-2 bg-black/25 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[#F5A623] to-emerald-400 rounded-full transition-all duration-500"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <div className="flex items-center justify-between text-[10px] text-[#BCD3E6] mt-2 gap-2">
              <span>
                Readiness: <strong className="text-white">{(header?.readiness_score ?? 0).toFixed(1)}%</strong>
              </span>
              <span>
                Coding:{" "}
                <strong className="text-white">
                  {header?.coding_accuracy !== null && header?.coding_accuracy !== undefined
                    ? `${header.coding_accuracy.toFixed(0)}%`
                    : "N/A"}
                </strong>
              </span>
              <span>
                Interview:{" "}
                <strong className="text-white">
                  {header?.interview_avg_score !== null && header?.interview_avg_score !== undefined
                    ? `${header.interview_avg_score.toFixed(0)}%`
                    : "N/A"}
                </strong>
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
