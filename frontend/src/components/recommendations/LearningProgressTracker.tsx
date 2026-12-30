"use client";

import React from "react";
import { Award, CheckCircle2, History, Clock } from "lucide-react";
import { LearningMilestone, RecommendationHistoryItem } from "@/types/recommendations";

interface LearningProgressTrackerProps {
  milestones: LearningMilestone[];
  recentHistory: RecommendationHistoryItem[];
  overallProgressPct: number;
  topicsCompleted: number;
  topicsInProgress: number;
  totalTracked: number;
}

export default function LearningProgressTracker({
  milestones,
  recentHistory,
  overallProgressPct,
  topicsCompleted,
  topicsInProgress,
  totalTracked,
}: LearningProgressTrackerProps) {
  return (
    <section
      aria-label="Learning Progress and Milestones"
      className="grid grid-cols-1 lg:grid-cols-12 gap-6"
    >
      {/* Milestones Panel */}
      <div className="lg:col-span-7 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] flex items-center justify-center">
              <Award className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-[#202B38] dark:text-slate-100">
                Learning Progress &amp; Milestones
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                {topicsCompleted} completed · {topicsInProgress} in progress · {totalTracked} topics tracked
              </p>
            </div>
          </div>
          <span className="text-sm font-extrabold text-[#123E63] dark:text-sky-300">
            {overallProgressPct.toFixed(1)}%
          </span>
        </div>

        <div className="w-full h-2 bg-[#F1F3F6] dark:bg-[#0B1522] rounded-full overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-[#123E63] to-[#F5A623] rounded-full transition-all duration-500"
            style={{ width: `${Math.min(100, Math.max(0, overallProgressPct))}%` }}
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {milestones.map((ms) => (
            <div
              key={ms.milestone_key}
              className={`p-3.5 rounded-xl border transition ${
                ms.earned
                  ? "bg-emerald-50/70 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/30"
                  : "bg-[#F8F9FA] dark:bg-[#0B1522] border-[#E5E9EF] dark:border-[#1E324B]"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <CheckCircle2
                    className={`w-4 h-4 shrink-0 ${
                      ms.earned ? "text-emerald-600 dark:text-emerald-400" : "text-[#8993A0]"
                    }`}
                  />
                  <span className="text-xs font-extrabold text-[#202B38] dark:text-slate-100">
                    {ms.title}
                  </span>
                </div>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-white/80 dark:bg-[#111F31] text-[#123E63] dark:text-sky-300 border border-[#E5E9EF] dark:border-[#1E324B] shrink-0">
                  {ms.progress_text}
                </span>
              </div>
              <p className="text-[11px] text-[#8993A0] dark:text-slate-400 mt-1.5 leading-relaxed">
                {ms.description}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Recent Learning Activity Log */}
      <div className="lg:col-span-5 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 flex items-center justify-center">
            <History className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-extrabold text-[#202B38] dark:text-slate-100">
              Saved Progress Activity
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Persisted learning actions stored in PostgreSQL
            </p>
          </div>
        </div>

        {recentHistory.length > 0 ? (
          <ul className="space-y-2.5 max-h-[280px] overflow-y-auto pr-1">
            {recentHistory.slice(0, 8).map((h) => (
              <li
                key={h.id}
                className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] flex items-start justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-bold text-[#202B38] dark:text-slate-100 truncate">
                    {h.topic_name}
                  </div>
                  <div className="text-[11px] text-[#8993A0] dark:text-slate-400 capitalize">
                    Action: <strong className="text-[#123E63] dark:text-sky-300">{h.action}</strong>
                  </div>
                </div>
                <span className="inline-flex items-center gap-1 text-[10px] text-[#8993A0] dark:text-slate-400 shrink-0">
                  <Clock className="w-3 h-3" />
                  <span>
                    {new Date(h.created_at).toLocaleDateString(undefined, {
                      month: "short",
                      day: "numeric",
                    })}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <div className="py-12 text-center text-xs text-[#8993A0] dark:text-slate-400 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
            Click &ldquo;Start Learning&rdquo;, &ldquo;Save&rdquo;, or &ldquo;Mark Completed&rdquo; on any recommendation to track your progress history here.
          </div>
        )}
      </div>
    </section>
  );
}
