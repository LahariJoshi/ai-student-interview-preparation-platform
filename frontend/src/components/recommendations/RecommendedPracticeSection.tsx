"use client";

import React from "react";
import Link from "next/link";
import { Code2, ArrowRight, RotateCcw, Sparkles, Lightbulb } from "lucide-react";
import { PracticeQuestionRec } from "@/types/recommendations";

interface RecommendedPracticeSectionProps {
  questions: PracticeQuestionRec[];
  activeMode: string;
  selectedTopic: string;
  selectedDifficulty: string;
  availableTopics: string[];
  isLoading?: boolean;
  onModeChange: (mode: string) => void;
  onTopicChange: (topic: string) => void;
  onDifficultyChange: (difficulty: string) => void;
}

export default function RecommendedPracticeSection({
  questions,
  activeMode,
  selectedTopic,
  selectedDifficulty,
  availableTopics,
  isLoading = false,
  onModeChange,
  onTopicChange,
  onDifficultyChange,
}: RecommendedPracticeSectionProps) {
  const topQuestion = questions[0];

  const modeBadge = (mode: string) => {
    switch (mode) {
      case "retry":
        return "bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-500/30";
      case "weak_topic":
        return "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300 border-amber-200 dark:border-amber-500/30";
      case "level_up":
        return "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30";
      case "revision":
        return "bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 border-[#BCD3E6] dark:border-sky-500/30";
      default:
        return "bg-slate-100 dark:bg-slate-800 text-[#5B6572] dark:text-slate-300 border-slate-200 dark:border-slate-700";
    }
  };

  return (
    <section
      aria-label="Recommended Practice Questions"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-5"
    >
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] flex items-center justify-center">
            <Code2 className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base sm:text-lg font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
              Recommended Practice Questions
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Verified coding problems selected from your weak topics, past retries, and skill progression
            </p>
          </div>
        </div>

        {topQuestion && (
          <Link
            href={topQuestion.href}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold shadow-sm transition self-start lg:self-auto whitespace-nowrap"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>Start Recommended Practice</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        )}
      </div>

      {/* Mode & Filter Controls */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] self-start">
          {[
            { val: "recommended", label: "Recommended Mix" },
            { val: "retry", label: "Retry Incorrect" },
            { val: "foundation", label: "Unsolved Next" },
            { val: "revision", label: "Revision" },
          ].map((m) => (
            <button
              key={m.val}
              type="button"
              onClick={() => onModeChange(m.val)}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                activeMode === m.val
                  ? "bg-[#123E63] text-white shadow-xs"
                  : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedTopic}
            onChange={(e) => onTopicChange(e.target.value)}
            aria-label="Practice topic filter"
            className="px-3 py-1.5 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100"
          >
            <option value="all">All Topics</option>
            {availableTopics.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>

          <select
            value={selectedDifficulty}
            onChange={(e) => onDifficultyChange(e.target.value)}
            aria-label="Practice difficulty filter"
            className="px-3 py-1.5 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100"
          >
            <option value="all">All Difficulties</option>
            <option value="Easy">Easy</option>
            <option value="Medium">Medium</option>
            <option value="Hard">Hard</option>
          </select>
        </div>
      </div>

      {/* Questions Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 animate-pulse">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 rounded-xl bg-slate-100 dark:bg-slate-800" />
          ))}
        </div>
      ) : questions.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {questions.map((q) => (
            <div
              key={q.question_id}
              className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between gap-3 hover:border-[#123E63] transition"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${modeBadge(q.recommendation_mode)}`}>
                    {q.recommendation_mode.replace("_", " ")}
                  </span>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-md ${
                      q.difficulty === "Easy"
                        ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                        : q.difficulty === "Medium"
                        ? "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300"
                        : "bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300"
                    }`}
                  >
                    {q.difficulty}
                  </span>
                </div>

                <div>
                  <h4 className="text-sm font-extrabold text-[#202B38] dark:text-slate-100">
                    {q.title}
                  </h4>
                  <div className="text-[11px] font-semibold text-[#123E63] dark:text-sky-300">
                    {q.topic}
                  </div>
                </div>

                <p className="text-xs text-[#8993A0] dark:text-slate-400 leading-relaxed">
                  {q.reason}
                </p>
              </div>

              <div className="pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B] flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1 text-[10px] text-[#8993A0] dark:text-slate-400">
                  <Lightbulb className="w-3 h-3 text-[#F5A623]" />
                  <span>{q.hints_count} hint{q.hints_count === 1 ? "" : "s"}</span>
                </span>

                <Link
                  href={q.href}
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#123E63] dark:text-sky-300 hover:underline"
                >
                  <span>{q.recommendation_mode === "retry" ? "Retry Problem" : "Solve Problem"}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="py-10 text-center space-y-2 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
          <RotateCcw className="w-6 h-6 text-[#BCD3E6] mx-auto" />
          <p className="text-xs font-bold text-[#202B38] dark:text-slate-100">
            No practice questions match this mode &amp; filter
          </p>
          <p className="text-[11px] text-[#8993A0] dark:text-slate-400">
            Switch to Recommended Mix or clear topic/difficulty filters to see more questions.
          </p>
        </div>
      )}
    </section>
  );
}
