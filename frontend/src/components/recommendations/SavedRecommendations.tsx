"use client";

import React, { useState } from "react";
import Link from "next/link";
import { BookmarkCheck, EyeOff, RotateCcw, ArrowRight, BookmarkX } from "lucide-react";
import { RecommendationCardData } from "@/types/recommendations";

interface SavedRecommendationsProps {
  savedItems: RecommendationCardData[];
  dismissedItems: RecommendationCardData[];
  busyTopicKey?: string | null;
  onToggleSave: (topicKey: string, nextSaved: boolean) => void;
  onToggleDismiss: (topicKey: string, nextDismissed: boolean) => void;
  onViewDetails: (item: RecommendationCardData) => void;
}

export default function SavedRecommendations({
  savedItems,
  dismissedItems,
  busyTopicKey,
  onToggleSave,
  onToggleDismiss,
  onViewDetails,
}: SavedRecommendationsProps) {
  const [tab, setTab] = useState<"saved" | "dismissed">("saved");

  return (
    <section
      aria-label="Saved and Dismissed Recommendations"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-4"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] flex items-center justify-center">
            <BookmarkCheck className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-extrabold text-[#202B38] dark:text-slate-100">
              Saved Queue &amp; Dismissed Topics
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Bookmarked topics for later study and dismissed items you can restore anytime
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] self-start sm:self-auto">
          <button
            type="button"
            onClick={() => setTab("saved")}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              tab === "saved"
                ? "bg-[#123E63] text-white"
                : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
            }`}
          >
            Saved ({savedItems.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("dismissed")}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
              tab === "dismissed"
                ? "bg-[#123E63] text-white"
                : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
            }`}
          >
            Dismissed ({dismissedItems.length})
          </button>
        </div>
      </div>

      {tab === "saved" ? (
        savedItems.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {savedItems.map((item) => (
              <div
                key={item.topic_key}
                className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between gap-3"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-[#123E63]/10 dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300">
                      {item.priority} priority
                    </span>
                    <button
                      type="button"
                      disabled={busyTopicKey === item.topic_key}
                      onClick={() => onToggleSave(item.topic_key, false)}
                      className="text-[11px] font-semibold text-[#8993A0] hover:text-rose-600 inline-flex items-center gap-1"
                    >
                      <BookmarkX className="w-3.5 h-3.5" />
                      <span>Remove</span>
                    </button>
                  </div>
                  <h4 className="text-sm font-extrabold text-[#202B38] dark:text-slate-100 mt-2">
                    {item.topic_name}
                  </h4>
                  <p className="text-[11px] text-[#8993A0] dark:text-slate-400 mt-1 line-clamp-2">
                    {item.recommended_action}
                  </p>
                </div>

                <div className="flex items-center justify-between gap-2 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
                  <button
                    type="button"
                    onClick={() => onViewDetails(item)}
                    className="text-[11px] font-bold text-[#123E63] dark:text-sky-300 hover:underline"
                  >
                    View Details
                  </button>
                  <Link
                    href={item.primary_cta_href}
                    className="text-[11px] font-bold text-[#F5A623] hover:underline inline-flex items-center gap-1"
                  >
                    <span>Practice</span>
                    <ArrowRight className="w-3 h-3" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="py-8 text-center text-xs text-[#8993A0] dark:text-slate-400 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
            No saved recommendations yet. Use the bookmark icon on any card to save topics for later.
          </div>
        )
      ) : dismissedItems.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {dismissedItems.map((item) => (
            <div
              key={item.topic_key}
              className="p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] flex items-center justify-between gap-3"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 text-[11px] text-[#8993A0] dark:text-slate-400">
                  <EyeOff className="w-3.5 h-3.5" />
                  <span>Dismissed</span>
                </div>
                <h4 className="text-sm font-bold text-[#202B38] dark:text-slate-100 truncate mt-0.5">
                  {item.topic_name}
                </h4>
              </div>
              <button
                type="button"
                disabled={busyTopicKey === item.topic_key}
                onClick={() => onToggleDismiss(item.topic_key, false)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-bold shrink-0"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Restore</span>
              </button>
            </div>
          ))}
        </div>
      ) : (
        <div className="py-8 text-center text-xs text-[#8993A0] dark:text-slate-400 border border-dashed border-[#E5E9EF] dark:border-[#1E324B] rounded-xl">
          No dismissed recommendations.
        </div>
      )}
    </section>
  );
}
