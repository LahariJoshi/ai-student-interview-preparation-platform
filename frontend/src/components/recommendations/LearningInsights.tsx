"use client";

import React from "react";
import Link from "next/link";
import {
  Sparkles,
  TrendingUp,
  TrendingDown,
  AlertTriangle,
  RotateCcw,
  ArrowRight,
  Cpu,
  Info,
} from "lucide-react";
import { LearningInsights as LearningInsightsType } from "@/types/recommendations";

interface LearningInsightsProps {
  insights?: LearningInsightsType | null;
  isLoading?: boolean;
}

export default function LearningInsights({
  insights,
  isLoading = false,
}: LearningInsightsProps) {
  if (isLoading && !insights) {
    return (
      <div className="bg-white dark:bg-[#111F31] rounded-2xl p-6 border border-[#E5E9EF] dark:border-[#1E324B] h-56 animate-pulse" />
    );
  }

  if (!insights) return null;

  const badgeTone = (severity: string) => {
    switch (severity) {
      case "positive":
        return "border-emerald-200 dark:border-emerald-500/30 bg-emerald-50/70 dark:bg-emerald-500/10 text-emerald-900 dark:text-emerald-200";
      case "warning":
        return "border-amber-200 dark:border-amber-500/30 bg-[#FFF6E8] dark:bg-amber-500/10 text-[#202B38] dark:text-amber-100";
      default:
        return "border-[#BCD3E6] dark:border-sky-500/30 bg-[#F0F5FA] dark:bg-sky-500/10 text-[#123E63] dark:text-sky-100";
    }
  };

  return (
    <section
      aria-label="AI-Powered Learning Insights"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-5"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] flex items-center justify-center">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base sm:text-lg font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
              AI-Powered Learning Insights
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Data-backed strengths, weak areas, accuracy shifts, and revision signals
            </p>
          </div>
        </div>

        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#F1F3F6] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] text-[11px] font-semibold text-[#123E63] dark:text-sky-300 self-start sm:self-auto">
          <Cpu className="w-3.5 h-3.5 text-[#F5A623]" />
          <span>
            {insights.ai_coach_source === "ollama"
              ? "LLM Coach + Deterministic Metrics"
              : "Deterministic Analytics Engine"}
          </span>
        </span>
      </div>

      {/* Natural Language Coach Summary */}
      {insights.ai_coach_summary && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-[#F0F5FA] to-[#FFF6E8]/60 dark:from-sky-500/10 dark:to-amber-500/10 border border-[#DCE8F2] dark:border-[#1E324B] text-xs sm:text-sm text-[#202B38] dark:text-slate-100 leading-relaxed">
          {insights.ai_coach_summary}
        </div>
      )}

      {!insights.has_sufficient_data && insights.minimum_data_message && (
        <div className="p-3.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-dashed border-[#BCD3E6] dark:border-[#1E324B] flex items-start gap-2.5 text-xs text-[#8993A0] dark:text-slate-300">
          <Info className="w-4 h-4 text-[#123E63] dark:text-sky-400 shrink-0 mt-0.5" />
          <span>{insights.minimum_data_message}</span>
        </div>
      )}

      {/* Quick Diagnostic Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-emerald-50/60 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/30">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300 uppercase">
            <TrendingUp className="w-3.5 h-3.5" />
            <span>Strongest Area</span>
          </div>
          <div className="text-sm font-extrabold text-[#202B38] dark:text-slate-100 mt-1">
            {insights.strongest_area || "Not established yet"}
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#B45309] dark:text-amber-300 uppercase">
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>Weakest Area</span>
          </div>
          <div className="text-sm font-extrabold text-[#202B38] dark:text-slate-100 mt-1">
            {insights.weakest_area || "No weak area flagged"}
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/10 border border-[#BCD3E6] dark:border-sky-500/30">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#123E63] dark:text-sky-300 uppercase">
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Needs Revision</span>
          </div>
          <div className="text-xs font-bold text-[#202B38] dark:text-slate-100 mt-1 truncate">
            {insights.topics_requiring_revision.length > 0
              ? insights.topics_requiring_revision.slice(0, 2).join(", ")
              : "All recent topics fresh"}
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#8993A0] dark:text-slate-400 uppercase">
            <TrendingDown className="w-3.5 h-3.5" />
            <span>Trend Signals</span>
          </div>
          <div className="text-xs font-bold text-[#202B38] dark:text-slate-100 mt-1 truncate">
            {insights.declining_topics.length > 0
              ? `Declining: ${insights.declining_topics.join(", ")}`
              : insights.improving_topics.length > 0
              ? `Improving: ${insights.improving_topics.join(", ")}`
              : "Steady baseline"}
          </div>
        </div>
      </div>

      {/* Insight Cards */}
      {insights.items.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {insights.items.map((item) => (
            <div
              key={item.id}
              className={`p-3.5 rounded-xl border flex flex-col justify-between gap-2 ${badgeTone(item.severity)}`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-extrabold">{item.title}</span>
                  {item.metric_value && (
                    <span className="px-2 py-0.5 rounded-md bg-white/70 dark:bg-black/25 text-[10px] font-bold">
                      {item.metric_value}
                    </span>
                  )}
                </div>
                <p className="text-[11px] opacity-90 mt-1 leading-relaxed">
                  {item.description}
                </p>
              </div>
              {item.cta_label && item.cta_href && (
                <Link
                  href={item.cta_href}
                  className="inline-flex items-center gap-1 text-[11px] font-bold hover:underline self-start"
                >
                  <span>{item.cta_label}</span>
                  <ArrowRight className="w-3 h-3" />
                </Link>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Recommended Next Activity Bar */}
      {insights.recommended_next_activity && (
        <div className="pt-3 border-t border-[#E5E9EF] dark:border-[#1E324B] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="text-xs text-[#202B38] dark:text-slate-200">
            <span className="font-extrabold text-[#123E63] dark:text-sky-300">Recommended Next Activity: </span>
            <span>{insights.recommended_next_activity}</span>
          </div>
          {insights.recommended_next_href && (
            <Link
              href={insights.recommended_next_href}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-bold transition self-start sm:self-auto whitespace-nowrap"
            >
              <span>Start Now</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          )}
        </div>
      )}
    </section>
  );
}
