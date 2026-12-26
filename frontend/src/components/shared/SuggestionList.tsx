"use client";

import React from "react";
import { AlertCircle, HelpCircle, Lightbulb, Quote } from "lucide-react";
import { ContextualSuggestion } from "@/types/resume";

interface SuggestionListProps {
  suggestions: ContextualSuggestion[];
  emptyMessage?: string;
}

const PRIORITY_STYLES: Record<string, string> = {
  high: "bg-red-50 text-red-700 border-red-200",
  medium: "bg-[#FFF6E8] text-[#B87400] border-[#F5A623]/40",
  low: "bg-[#F1F5F9] text-[#123E63] border-[#CBD5E1]",
};

export default function SuggestionList({
  suggestions,
  emptyMessage = "No improvement suggestions generated.",
}: SuggestionListProps) {
  if (!suggestions || suggestions.length === 0) {
    return (
      <div className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] text-xs text-[#8993A0]">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {suggestions.map((item, idx) => {
        const badgeClass = PRIORITY_STYLES[item.priority] || PRIORITY_STYLES.medium;
        const isMissing = item.resume_evidence?.startsWith("MISSING_ELEMENT");

        return (
          <div
            key={`${item.problem_identified.slice(0, 24)}-${idx}`}
            className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] space-y-2.5 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold text-[#202B38]">
                <Lightbulb className="w-4 h-4 text-[#F5A623] shrink-0" />
                <span>{item.problem_identified}</span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <span
                  className={`px-2 py-0.5 rounded-full border text-[10px] font-bold uppercase ${badgeClass}`}
                >
                  {item.priority}
                </span>
                {item.requires_user_input && (
                  <span className="px-2 py-0.5 rounded-full border border-[#123E63]/20 bg-[#123E63]/10 text-[#123E63] text-[10px] font-bold inline-flex items-center gap-1">
                    <HelpCircle className="w-3 h-3" />
                    Input Needed
                  </span>
                )}
              </div>
            </div>

            <p className="text-[#52606D] leading-relaxed">
              <span className="font-semibold text-[#202B38]">Why it matters: </span>
              {item.why_it_matters}
            </p>

            <div className="p-2.5 rounded-lg bg-white border border-[#E5E9EF] flex items-start gap-2 text-[11px]">
              {isMissing ? (
                <AlertCircle className="w-3.5 h-3.5 text-[#F5A623] shrink-0 mt-0.5" />
              ) : (
                <Quote className="w-3.5 h-3.5 text-[#123E63] shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <span className="font-semibold text-[#123E63]">Resume Evidence: </span>
                <span className="text-[#52606D] break-words">{item.resume_evidence}</span>
              </div>
            </div>

            <p className="text-[#202B38] leading-relaxed">
              <span className="font-semibold text-[#123E63]">Suggested Improvement: </span>
              {item.suggested_improvement}
            </p>

            {item.missing_info_prompt && (
              <p className="text-[11px] text-[#123E63] bg-[#F0F5FA] border border-[#BCD3E6] rounded-lg px-3 py-2">
                <span className="font-bold">Details to add: </span>
                {item.missing_info_prompt}
              </p>
            )}

            {item.rewritten_example && (
              <div className="p-2.5 rounded-lg bg-emerald-50/70 border border-emerald-200 text-[11px] text-emerald-950">
                <span className="font-bold text-emerald-800 block mb-0.5">
                  Fact-Preserving Example Rewrite:
                </span>
                <span>{item.rewritten_example}</span>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
