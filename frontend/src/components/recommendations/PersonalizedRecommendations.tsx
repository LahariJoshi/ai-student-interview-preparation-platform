"use client";

import React from "react";
import { Compass, ChevronLeft, ChevronRight, RotateCcw } from "lucide-react";
import { RecommendationCardData } from "@/types/recommendations";
import RecommendationCard from "./RecommendationCard";

interface PersonalizedRecommendationsProps {
  recommendations: RecommendationCardData[];
  totalCount: number;
  page: number;
  totalPages: number;
  isLoading?: boolean;
  busyTopicKey?: string | null;
  onPageChange: (page: number) => void;
  onClearFilters: () => void;
  onStartLearning: (topicKey: string) => void;
  onMarkCompleted: (topicKey: string) => void;
  onToggleSave: (topicKey: string, nextSaved: boolean) => void;
  onToggleDismiss: (topicKey: string, nextDismissed: boolean) => void;
  onViewDetails: (item: RecommendationCardData) => void;
}

export default function PersonalizedRecommendations({
  recommendations,
  totalCount,
  page,
  totalPages,
  isLoading = false,
  busyTopicKey,
  onPageChange,
  onClearFilters,
  onStartLearning,
  onMarkCompleted,
  onToggleSave,
  onToggleDismiss,
  onViewDetails,
}: PersonalizedRecommendationsProps) {
  return (
    <section aria-label="Personalized Recommendations" className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] flex items-center justify-center">
            <Compass className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-lg font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
              Personalized Recommendations
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              {totalCount} recommendation{totalCount === 1 ? "" : "s"} ranked by impact, accuracy gaps, and prerequisite readiness
            </p>
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5 animate-pulse">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div
              key={i}
              className="h-72 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]"
            />
          ))}
        </div>
      ) : recommendations.length > 0 ? (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
            {recommendations.map((item) => (
              <RecommendationCard
                key={item.topic_key}
                item={item}
                busyTopicKey={busyTopicKey}
                onStartLearning={onStartLearning}
                onMarkCompleted={onMarkCompleted}
                onToggleSave={onToggleSave}
                onToggleDismiss={onToggleDismiss}
                onViewDetails={onViewDetails}
              />
            ))}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs">
              <span className="text-[#8993A0] dark:text-slate-400">
                Page <strong className="text-[#202B38] dark:text-slate-100">{page}</strong> of {totalPages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => onPageChange(Math.max(1, page - 1))}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Prev</span>
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => onPageChange(Math.min(totalPages, page + 1))}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 disabled:opacity-40"
                >
                  <span>Next</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="bg-white dark:bg-[#111F31] rounded-2xl p-10 text-center border border-dashed border-[#E5E9EF] dark:border-[#1E324B] space-y-3">
          <Compass className="w-8 h-8 text-[#BCD3E6] mx-auto" />
          <div className="text-sm font-bold text-[#202B38] dark:text-slate-100">
            No recommendations match your active filters
          </div>
          <p className="text-xs text-[#8993A0] dark:text-slate-400">
            Try clearing your search or status filter to view the complete personalized plan.
          </p>
          <button
            type="button"
            onClick={onClearFilters}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-bold transition"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Filters</span>
          </button>
        </div>
      )}
    </section>
  );
}
