"use client";

import React from "react";
import Link from "next/link";
import {
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  EyeOff,
  RotateCcw,
  Play,
  ArrowRight,
  Clock,
  Info,
  TrendingUp,
  TrendingDown,
  Code2,
  Mic,
  FileText,
} from "lucide-react";
import { RecommendationCardData } from "@/types/recommendations";

interface RecommendationCardProps {
  item: RecommendationCardData;
  busyTopicKey?: string | null;
  onStartLearning: (topicKey: string) => void;
  onMarkCompleted: (topicKey: string) => void;
  onToggleSave: (topicKey: string, nextSaved: boolean) => void;
  onToggleDismiss: (topicKey: string, nextDismissed: boolean) => void;
  onViewDetails: (item: RecommendationCardData) => void;
}

export default function RecommendationCard({
  item,
  busyTopicKey,
  onStartLearning,
  onMarkCompleted,
  onToggleSave,
  onToggleDismiss,
  onViewDetails,
}: RecommendationCardProps) {
  const isBusy = busyTopicKey === item.topic_key;

  const priorityBadge =
    item.priority === "high"
      ? "bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-500/30"
      : item.priority === "medium"
      ? "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300 border-amber-200 dark:border-amber-500/30"
      : "bg-slate-100 dark:bg-slate-800 text-[#5B6572] dark:text-slate-300 border-slate-200 dark:border-slate-700";

  const statusBadge =
    item.learning_status === "completed"
      ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30"
      : item.learning_status === "in_progress"
      ? "bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 border-[#BCD3E6] dark:border-sky-500/30"
      : item.learning_status === "needs_review"
      ? "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300 border-amber-200 dark:border-amber-500/30"
      : "bg-slate-100 dark:bg-slate-800 text-[#8993A0] dark:text-slate-400 border-slate-200 dark:border-slate-700";

  const DomainIcon =
    item.source_domain === "interview"
      ? Mic
      : item.source_domain === "resume_ats"
      ? FileText
      : Code2;

  const accuracyLabel =
    item.accuracy_percentage !== null && item.accuracy_percentage !== undefined && Number.isFinite(item.accuracy_percentage)
      ? `${item.accuracy_percentage.toFixed(1)}%`
      : "N/A";

  const progressPct = Math.min(100, Math.max(0, Number(item.completion_progress_pct ?? 0)));

  return (
    <article className="bg-white dark:bg-[#111F31] rounded-2xl p-5 shadow-card hover:shadow-card-hover border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between gap-4 transition-all">
      <div className="space-y-3.5">
        {/* Top Metadata Row */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${priorityBadge}`}>
              {item.priority} priority
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#123E63]/10 dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300">
              {item.category_label}
            </span>
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${statusBadge}`}>
              {item.learning_status.replace("_", " ")}
            </span>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onToggleSave(item.topic_key, !item.is_saved)}
              aria-label={item.is_saved ? `Unsave ${item.topic_name}` : `Save ${item.topic_name} for later`}
              title={item.is_saved ? "Saved for Later" : "Save for Later"}
              className={`p-1.5 rounded-lg border transition ${
                item.is_saved
                  ? "bg-[#FFF6E8] dark:bg-amber-500/15 border-[#F5A623]/40 text-[#F5A623]"
                  : "bg-[#F8F9FA] dark:bg-[#0B1522] border-[#E5E9EF] dark:border-[#1E324B] text-[#8993A0] hover:text-[#123E63] dark:hover:text-white"
              }`}
            >
              {item.is_saved ? <BookmarkCheck className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
            </button>

            <button
              type="button"
              disabled={isBusy}
              onClick={() => onToggleDismiss(item.topic_key, !item.is_dismissed)}
              aria-label={item.is_dismissed ? `Restore ${item.topic_name}` : `Dismiss ${item.topic_name}`}
              title={item.is_dismissed ? "Restore Recommendation" : "Dismiss Recommendation"}
              className="p-1.5 rounded-lg bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#8993A0] hover:text-rose-600 dark:hover:text-rose-300 transition"
            >
              {item.is_dismissed ? <RotateCcw className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* Title & Domain */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 flex items-center justify-center shrink-0">
              <DomainIcon className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h4 className="text-base font-extrabold text-[#202B38] dark:text-slate-100 truncate">
                {item.topic_name}
              </h4>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#8993A0] dark:text-slate-400">
                <span>Difficulty: <strong className="text-[#202B38] dark:text-slate-200">{item.difficulty_level}</strong></span>
                {item.estimated_duration_label && (
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    <span>{item.estimated_duration_label}</span>
                  </span>
                )}
                {item.recent_trend === "improving" && (
                  <span className="inline-flex items-center gap-0.5 text-emerald-600 dark:text-emerald-300 font-semibold">
                    <TrendingUp className="w-3 h-3" />
                    Improving
                  </span>
                )}
                {item.recent_trend === "declining" && (
                  <span className="inline-flex items-center gap-0.5 text-rose-600 dark:text-rose-300 font-semibold">
                    <TrendingDown className="w-3 h-3" />
                    Declining
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Metrics Strip */}
        <div className="grid grid-cols-3 gap-2 p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-center">
          <div>
            <div className="text-[10px] text-[#8993A0] dark:text-slate-400 uppercase font-semibold">Accuracy</div>
            <div className="text-sm font-extrabold text-[#202B38] dark:text-slate-100">{accuracyLabel}</div>
          </div>
          <div>
            <div className="text-[10px] text-[#8993A0] dark:text-slate-400 uppercase font-semibold">Attempted</div>
            <div className="text-sm font-extrabold text-[#202B38] dark:text-slate-100">{item.questions_attempted}</div>
          </div>
          <div>
            <div className="text-[10px] text-[#8993A0] dark:text-slate-400 uppercase font-semibold">Correct / Solved</div>
            <div className="text-sm font-extrabold text-[#202B38] dark:text-slate-100">{item.questions_solved}</div>
          </div>
        </div>

        {/* Explainable Reason & Suggested Action */}
        <div className="space-y-2 text-xs">
          <div className="p-3 rounded-xl bg-[#F0F5FA]/70 dark:bg-sky-500/5 border border-[#DCE8F2] dark:border-[#1E324B]">
            <span className="font-bold text-[#123E63] dark:text-sky-300">Why recommended: </span>
            <span className="text-[#202B38] dark:text-slate-200 leading-relaxed">{item.reason}</span>
          </div>

          <div className="text-[#202B38] dark:text-slate-300">
            <span className="font-bold text-[#F5A623]">Suggested action: </span>
            <span>{item.recommended_action}</span>
          </div>

          {item.suggested_learning_path.length > 0 && (
            <div className="text-[11px] text-[#8993A0] dark:text-slate-400">
              <span className="font-semibold text-[#202B38] dark:text-slate-300">Path: </span>
              {item.suggested_learning_path.slice(0, 2).join(" → ")}
            </div>
          )}
        </div>

        {/* Mastery Progress Bar */}
        <div>
          <div className="flex items-center justify-between text-[11px] mb-1">
            <span className="text-[#8993A0] dark:text-slate-400 font-medium">Completion progress</span>
            <span className="font-bold text-[#202B38] dark:text-slate-100">{progressPct.toFixed(0)}%</span>
          </div>
          <div className="w-full h-1.5 bg-[#F1F3F6] dark:bg-slate-800 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                item.learning_status === "completed" ? "bg-emerald-500" : "bg-[#F5A623]"
              }`}
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>
      </div>

      {/* Functional Action Buttons */}
      <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onStartLearning(item.topic_key)}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-[11px] font-bold transition disabled:opacity-50"
        >
          <Play className="w-3 h-3" />
          <span>{item.learning_status === "in_progress" ? "Continue Learning" : "Start Learning"}</span>
        </button>

        <Link
          href={item.primary_cta_href}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-[11px] font-bold transition"
        >
          <span>Practice Questions</span>
          <ArrowRight className="w-3 h-3" />
        </Link>

        <button
          type="button"
          onClick={() => onViewDetails(item)}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 hover:border-[#123E63] text-[11px] font-semibold transition"
        >
          <Info className="w-3 h-3" />
          <span>Topic Details</span>
        </button>

        {item.learning_status !== "completed" && (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onMarkCompleted(item.topic_key)}
            title={item.completion_requirement}
            className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border text-[11px] font-semibold transition disabled:opacity-50 ${
              item.meets_completion_criteria
                ? "bg-emerald-50 dark:bg-emerald-500/15 border-emerald-300 dark:border-emerald-500/30 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100"
                : "bg-[#F8F9FA] dark:bg-[#0B1522] border-[#E5E9EF] dark:border-[#1E324B] text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-slate-200"
            }`}
          >
            <CheckCircle2 className="w-3 h-3" />
            <span>Mark Completed</span>
          </button>
        )}
      </div>
    </article>
  );
}
