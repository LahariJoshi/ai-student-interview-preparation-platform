"use client";

import React from "react";
import Link from "next/link";
import {
  X,
  CheckCircle2,
  AlertTriangle,
  BookOpen,
  Code2,
  ArrowRight,
  Lightbulb,
  Layers,
  ShieldAlert,
} from "lucide-react";
import { RecommendationCardData } from "@/types/recommendations";

interface TopicDetailModalProps {
  topic: RecommendationCardData | null;
  onClose: () => void;
  onStartLearning: (topicKey: string) => void;
  onMarkCompleted: (topicKey: string) => void;
}

export default function TopicDetailModal({
  topic,
  onClose,
  onStartLearning,
  onMarkCompleted,
}: TopicDetailModalProps) {
  if (!topic) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${topic.topic_name} learning details`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 backdrop-blur-sm p-4 overflow-y-auto"
    >
      <div className="bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] rounded-2xl shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-5 sm:p-6 space-y-5">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-1.5">
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-[#123E63]/10 dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300">
                {topic.category_label}
              </span>
              <span
                className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                  topic.priority === "high"
                    ? "bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300"
                    : topic.priority === "medium"
                    ? "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623]"
                    : "bg-slate-100 dark:bg-slate-800 text-[#8993A0] dark:text-slate-300"
                }`}
              >
                {topic.priority} priority ({topic.priority_score})
              </span>
            </div>
            <h3 className="text-xl font-extrabold text-[#202B38] dark:text-slate-100">
              {topic.topic_name}
            </h3>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close topic details"
            className="p-2 rounded-xl bg-[#F1F3F6] dark:bg-[#0B1522] text-[#8993A0] hover:text-[#202B38] dark:hover:text-white transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Performance & Priority Breakdown */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="text-[#8993A0] dark:text-slate-400">Accuracy</div>
            <div className="text-base font-extrabold text-[#202B38] dark:text-slate-100 mt-0.5">
              {topic.accuracy_percentage !== null ? `${topic.accuracy_percentage.toFixed(1)}%` : "N/A"}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="text-[#8993A0] dark:text-slate-400">Solved / Attempted</div>
            <div className="text-base font-extrabold text-[#202B38] dark:text-slate-100 mt-0.5">
              {topic.questions_solved} / {topic.questions_attempted}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="text-[#8993A0] dark:text-slate-400">Bank Total</div>
            <div className="text-base font-extrabold text-[#202B38] dark:text-slate-100 mt-0.5">
              {topic.total_questions}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="text-[#8993A0] dark:text-slate-400">Est. Time</div>
            <div className="text-base font-extrabold text-[#202B38] dark:text-slate-100 mt-0.5">
              {topic.estimated_duration_label || "Self-paced"}
            </div>
          </div>
        </div>

        {/* Why Recommended & Priority Factors */}
        <div className="p-4 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/10 border border-[#BCD3E6] dark:border-sky-500/30 space-y-2.5">
          <div className="text-xs font-bold text-[#123E63] dark:text-sky-200">
            Why This Is Recommended
          </div>
          <p className="text-xs text-[#202B38] dark:text-slate-200 leading-relaxed">
            {topic.reason}
          </p>
          {topic.priority_factors.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {topic.priority_factors.map((f, i) => (
                <span
                  key={i}
                  title={f.detail}
                  className="px-2 py-0.5 rounded-md bg-white/80 dark:bg-[#0B1522] border border-[#BCD3E6] dark:border-[#1E324B] text-[10px] font-semibold text-[#123E63] dark:text-sky-300"
                >
                  {f.factor}: {f.impact}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Prerequisites & Key Concepts */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#202B38] dark:text-slate-100">
              <Layers className="w-3.5 h-3.5 text-[#123E63] dark:text-sky-400" />
              <span>Key Concepts</span>
            </div>
            <ul className="space-y-1 text-xs text-[#8993A0] dark:text-slate-300">
              {(topic.key_concepts.length > 0 ? topic.key_concepts : ["Core problem patterns"]).map((c, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0 mt-0.5" />
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#202B38] dark:text-slate-100">
              <ShieldAlert className="w-3.5 h-3.5 text-[#F5A623]" />
              <span>Common Pitfalls</span>
            </div>
            <ul className="space-y-1 text-xs text-[#8993A0] dark:text-slate-300">
              {(topic.common_pitfalls.length > 0 ? topic.common_pitfalls : ["Verify boundary and empty-input cases"]).map((p, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-[#F5A623] shrink-0 mt-0.5" />
                  <span>{p}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Suggested Learning Path */}
        {topic.suggested_learning_path.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#202B38] dark:text-slate-100">
              <BookOpen className="w-3.5 h-3.5 text-[#123E63] dark:text-sky-400" />
              <span>Suggested Learning Path</span>
            </div>
            <ol className="space-y-1.5 text-xs text-[#202B38] dark:text-slate-200">
              {topic.suggested_learning_path.map((step, i) => (
                <li
                  key={i}
                  className="flex items-start gap-2.5 p-2.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]"
                >
                  <span className="w-5 h-5 rounded-full bg-[#123E63] text-white text-[10px] font-bold flex items-center justify-center shrink-0">
                    {i + 1}
                  </span>
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          </div>
        )}

        {/* Question Bank Hints */}
        {topic.sample_hints.length > 0 && (
          <div className="p-4 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#202B38] dark:text-amber-200">
              <Lightbulb className="w-3.5 h-3.5 text-[#F5A623]" />
              <span>Pattern Hints from Question Bank</span>
            </div>
            <ul className="space-y-1 text-xs text-[#202B38] dark:text-amber-100">
              {topic.sample_hints.map((h, i) => (
                <li key={i}>• {h}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Direct Recommended Questions */}
        {topic.recommended_questions.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[#202B38] dark:text-slate-100">
              <Code2 className="w-3.5 h-3.5 text-[#F5A623]" />
              <span>Recommended Questions in {topic.topic_name}</span>
            </div>
            <div className="space-y-2">
              {topic.recommended_questions.map((q) => (
                <Link
                  key={q.question_id}
                  href={q.href}
                  className="flex items-center justify-between gap-3 p-3 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] hover:border-[#123E63] transition"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[#202B38] dark:text-slate-100 truncate">
                      {q.title}
                    </div>
                    <div className="text-[11px] text-[#8993A0] dark:text-slate-400 truncate">
                      {q.difficulty} · {q.reason}
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs font-bold text-[#123E63] dark:text-sky-300 shrink-0">
                    <span>Solve</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </Link>
              ))}
            </div>
          </div>
        )}

        {/* Completion Requirement & Modal Actions */}
        <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="text-[11px] text-[#8993A0] dark:text-slate-400">
            <strong className="text-[#202B38] dark:text-slate-200">Completion Criteria:</strong>{" "}
            {topic.completion_requirement}
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => onStartLearning(topic.topic_key)}
              className="px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-bold transition"
            >
              Start Learning
            </button>
            {topic.learning_status !== "completed" && (
              <button
                type="button"
                onClick={() => onMarkCompleted(topic.topic_key)}
                className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition"
              >
                Mark Completed
              </button>
            )}
            <Link
              href={topic.primary_cta_href}
              className="px-3.5 py-2 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold transition inline-flex items-center gap-1"
            >
              <span>{topic.primary_cta_label}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
