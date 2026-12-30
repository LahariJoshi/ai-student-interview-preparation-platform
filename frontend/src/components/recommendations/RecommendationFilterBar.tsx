"use client";

import React from "react";
import { Search, SlidersHorizontal, RotateCcw } from "lucide-react";

interface RecommendationFilterBarProps {
  search: string;
  priority: string;
  difficulty: string;
  status: string;
  category: string;
  sortBy: string;
  totalResults: number;
  onSearchChange: (val: string) => void;
  onPriorityChange: (val: string) => void;
  onDifficultyChange: (val: string) => void;
  onStatusChange: (val: string) => void;
  onCategoryChange: (val: string) => void;
  onSortByChange: (val: string) => void;
  onClearFilters: () => void;
}

export default function RecommendationFilterBar({
  search,
  priority,
  difficulty,
  status,
  category,
  sortBy,
  totalResults,
  onSearchChange,
  onPriorityChange,
  onDifficultyChange,
  onStatusChange,
  onCategoryChange,
  onSortByChange,
  onClearFilters,
}: RecommendationFilterBarProps) {
  const hasActiveFilter =
    search.trim() !== "" ||
    priority !== "all" ||
    difficulty !== "all" ||
    status !== "all" ||
    category !== "all" ||
    sortBy !== "priority";

  return (
    <section
      aria-label="Recommendation Filters"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-4 sm:p-5 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-3"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-bold text-[#202B38] dark:text-slate-100">
          <SlidersHorizontal className="w-4 h-4 text-[#F5A623]" />
          <span>Filter &amp; Sort Personalized Recommendations</span>
          <span className="px-2 py-0.5 rounded-full bg-[#F1F3F6] dark:bg-[#0B1522] text-[#8993A0] dark:text-slate-400 text-[11px] font-semibold">
            {totalResults} showing
          </span>
        </div>

        {hasActiveFilter && (
          <button
            type="button"
            onClick={onClearFilters}
            className="inline-flex items-center gap-1.5 text-xs font-bold text-[#123E63] dark:text-sky-300 hover:underline self-start sm:self-auto"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Clear All Filters</span>
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        {/* Search */}
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-[#8993A0] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search by topic or skill..."
            aria-label="Search recommendations by topic"
            className="w-full pl-9 pr-3 py-2 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100 placeholder-[#8993A0] focus:outline-none focus:ring-2 focus:ring-[#123E63]/40"
          />
        </div>

        {/* Priority */}
        <select
          value={priority}
          onChange={(e) => onPriorityChange(e.target.value)}
          aria-label="Filter by priority"
          className="px-3 py-2 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100 font-medium focus:outline-none focus:ring-2 focus:ring-[#123E63]/40"
        >
          <option value="all">All Priorities</option>
          <option value="high">High Priority</option>
          <option value="medium">Medium Priority</option>
          <option value="low">Low Priority</option>
        </select>

        {/* Difficulty */}
        <select
          value={difficulty}
          onChange={(e) => onDifficultyChange(e.target.value)}
          aria-label="Filter by difficulty"
          className="px-3 py-2 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100 font-medium focus:outline-none focus:ring-2 focus:ring-[#123E63]/40"
        >
          <option value="all">All Difficulties</option>
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </select>

        {/* Status */}
        <select
          value={status}
          onChange={(e) => onStatusChange(e.target.value)}
          aria-label="Filter by learning status"
          className="px-3 py-2 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100 font-medium focus:outline-none focus:ring-2 focus:ring-[#123E63]/40"
        >
          <option value="all">All Statuses</option>
          <option value="not_started">Not Started</option>
          <option value="in_progress">In Progress</option>
          <option value="completed">Completed</option>
          <option value="needs_review">Needs Review</option>
          <option value="saved">Saved for Later</option>
          <option value="dismissed">Dismissed</option>
        </select>

        {/* Sort */}
        <select
          value={sortBy}
          onChange={(e) => onSortByChange(e.target.value)}
          aria-label="Sort recommendations"
          className="px-3 py-2 rounded-xl text-xs bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-100 font-medium focus:outline-none focus:ring-2 focus:ring-[#123E63]/40"
        >
          <option value="priority">Sort: Highest Priority</option>
          <option value="accuracy">Sort: Lowest Accuracy First</option>
          <option value="accuracy_desc">Sort: Highest Accuracy First</option>
          <option value="recent">Sort: Recently Practiced</option>
        </select>
      </div>

      {/* Category Pills */}
      <div className="flex flex-wrap items-center gap-1.5 pt-1">
        {[
          { val: "all", label: "All Categories" },
          { val: "improve_weak_topics", label: "Improve Weak Topics" },
          { val: "strengthen_skills", label: "Strengthen Skills" },
          { val: "learn_new_topics", label: "Learn New Topics" },
          { val: "practice_questions", label: "Practice More" },
          { val: "interview_prep", label: "Interview Prep" },
          { val: "revision", label: "Revision" },
          { val: "advanced_learning", label: "Advanced Learning" },
        ].map((cat) => (
          <button
            key={cat.val}
            type="button"
            onClick={() => onCategoryChange(cat.val)}
            className={`px-3 py-1.5 rounded-xl text-[11px] font-bold transition ${
              category === cat.val
                ? "bg-[#123E63] text-white shadow-xs"
                : "bg-[#F1F3F6] dark:bg-[#0B1522] text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white border border-transparent hover:border-[#E5E9EF] dark:hover:border-[#1E324B]"
            }`}
          >
            {cat.label}
          </button>
        ))}
      </div>
    </section>
  );
}
