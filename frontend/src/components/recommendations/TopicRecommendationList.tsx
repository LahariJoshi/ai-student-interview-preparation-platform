"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import { Layers, ArrowRight, Search } from "lucide-react";
import { TopicRecommendationRow } from "@/types/recommendations";

interface TopicRecommendationListProps {
  topics: TopicRecommendationRow[];
  isLoading?: boolean;
}

type TopicFilterTab = "all" | "weak" | "strong" | "not_started" | "in_progress" | "completed";

export default function TopicRecommendationList({
  topics,
  isLoading = false,
}: TopicRecommendationListProps) {
  const [filterTab, setFilterTab] = useState<TopicFilterTab>("all");
  const [query, setQuery] = useState("");

  const filteredTopics = useMemo(() => {
    return topics.filter((row) => {
      if (filterTab === "weak" && row.strength_status !== "weak") return false;
      if (filterTab === "strong" && row.strength_status !== "strong") return false;
      if (
        (filterTab === "not_started" || filterTab === "in_progress" || filterTab === "completed") &&
        row.learning_status !== filterTab
      ) {
        return false;
      }
      if (query.trim() && !row.topic_name.toLowerCase().includes(query.trim().toLowerCase())) {
        return false;
      }
      return true;
    });
  }, [topics, filterTab, query]);

  return (
    <section
      aria-label="Topic-Wise Recommendations"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-5"
    >
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 flex items-center justify-center">
            <Layers className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base sm:text-lg font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
              Topic-Wise Learning Analysis
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Consistent with Performance Dashboard calculations across {topics.length} coding &amp; interview topics
            </p>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#8993A0] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter topics..."
              aria-label="Filter topic table"
              className="pl-8 pr-3 py-1.5 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100"
            />
          </div>

          <div className="flex flex-wrap items-center gap-1 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B]">
            {(
              [
                { val: "all", label: "All" },
                { val: "weak", label: "Weak" },
                { val: "strong", label: "Strong" },
                { val: "not_started", label: "Not Started" },
                { val: "in_progress", label: "In Progress" },
                { val: "completed", label: "Completed" },
              ] as const
            ).map((t) => (
              <button
                key={t.val}
                type="button"
                onClick={() => setFilterTab(t.val)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition ${
                  filterTab === t.val
                    ? "bg-[#123E63] text-white shadow-xs"
                    : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {isLoading && topics.length === 0 ? (
        <div className="space-y-2 animate-pulse">
          {[1, 2, 3, 4].map((r) => (
            <div key={r} className="h-11 rounded-xl bg-slate-100 dark:bg-slate-800" />
          ))}
        </div>
      ) : filteredTopics.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#E5E9EF] dark:border-[#1E324B] text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 uppercase tracking-wider">
                <th className="py-3 px-3">Topic</th>
                <th className="py-3 px-3">Bank / Total</th>
                <th className="py-3 px-3">Attempted</th>
                <th className="py-3 px-3">Correct / Incorrect</th>
                <th className="py-3 px-3">Accuracy</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3">Priority</th>
                <th className="py-3 px-3">Recommended Next Step</th>
                <th className="py-3 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E9EF] dark:divide-[#1E324B] text-xs">
              {filteredTopics.map((row) => (
                <tr
                  key={row.topic_key}
                  className="hover:bg-[#F8F9FA] dark:hover:bg-[#0B1522]/70 transition"
                >
                  <td className="py-3 px-3 font-bold text-[#202B38] dark:text-slate-100 whitespace-nowrap">
                    <div>{row.topic_name}</div>
                    <div className="text-[10px] font-medium text-[#8993A0] dark:text-slate-400 capitalize">
                      {row.source_domain} · {row.tier}
                    </div>
                  </td>
                  <td className="py-3 px-3 text-[#202B38] dark:text-slate-200 font-semibold">
                    {row.total_questions}
                  </td>
                  <td className="py-3 px-3 text-[#202B38] dark:text-slate-200">
                    {row.questions_attempted} <span className="text-[#8993A0]">({row.questions_solved} solved)</span>
                  </td>
                  <td className="py-3 px-3 whitespace-nowrap">
                    <span className="text-emerald-600 dark:text-emerald-300 font-bold">{row.correct_answers}</span>
                    <span className="text-[#8993A0] mx-1">/</span>
                    <span className="text-rose-600 dark:text-rose-300 font-bold">{row.incorrect_answers}</span>
                  </td>
                  <td className="py-3 px-3 font-extrabold text-[#202B38] dark:text-slate-100">
                    {row.accuracy_percentage !== null ? `${row.accuracy_percentage.toFixed(1)}%` : "N/A"}
                  </td>
                  <td className="py-3 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold whitespace-nowrap ${
                        row.learning_status === "completed"
                          ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                          : row.learning_status === "in_progress"
                          ? "bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300"
                          : "bg-slate-100 dark:bg-slate-800 text-[#8993A0] dark:text-slate-400"
                      }`}
                    >
                      {row.learning_status.replace("_", " ")}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        row.priority === "high"
                          ? "bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300"
                          : row.priority === "medium"
                          ? "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300"
                          : "bg-slate-100 dark:bg-slate-800 text-[#5B6572] dark:text-slate-300"
                      }`}
                    >
                      {row.priority}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-[#8993A0] dark:text-slate-300 max-w-[260px]">
                    {row.recommended_next_step}
                  </td>
                  <td className="py-3 px-3 text-right whitespace-nowrap">
                    <Link
                      href={row.practice_href}
                      className="inline-flex items-center gap-1 font-bold text-[#123E63] dark:text-sky-300 hover:underline"
                    >
                      <span>Practice</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="py-10 text-center text-xs text-[#8993A0] dark:text-slate-400">
          No topics match this filter.
        </div>
      )}
    </section>
  );
}
