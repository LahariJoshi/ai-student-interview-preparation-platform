"use client";

import React from "react";
import Link from "next/link";
import {
  Sparkles,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  ArrowRight,
  Award,
  Flame,
  Info,
} from "lucide-react";
import { PerformanceInsights, Milestone } from "@/types/dashboard";

interface PerformanceInsightsSectionProps {
  insights?: PerformanceInsights | null;
  milestones?: Milestone[];
  isLoading?: boolean;
}

export default function PerformanceInsightsSection({
  insights,
  milestones = [],
  isLoading = false,
}: PerformanceInsightsSectionProps) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-pulse">
        <div className="lg:col-span-8 h-64 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]" />
        <div className="lg:col-span-4 h-64 rounded-2xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B]" />
      </div>
    );
  }

  const hasSufficient = Boolean(insights?.has_sufficient_data);
  const items = insights?.insights || [];
  const strongest = insights?.strongest_topics || [];
  const weakest = insights?.weakest_topics || [];
  const priorities = insights?.suggested_priorities || [];

  const badgeStyle = (severity: string) => {
    switch (severity) {
      case "positive":
        return "border-emerald-200 dark:border-emerald-500/30 bg-emerald-50/70 dark:bg-emerald-500/10 text-emerald-900 dark:text-emerald-200";
      case "warning":
        return "border-amber-200 dark:border-amber-500/30 bg-[#FFF6E8] dark:bg-amber-500/10 text-[#202B38] dark:text-amber-100";
      case "action":
        return "border-[#BCD3E6] dark:border-sky-500/30 bg-[#F0F5FA] dark:bg-sky-500/10 text-[#123E63] dark:text-sky-100";
      default:
        return "border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8F9FA] dark:bg-[#0B1522] text-[#202B38] dark:text-slate-200";
    }
  };

  return (
    <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left 8 cols: Intelligent Performance Insights & Recommendations */}
      <div className="lg:col-span-8 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#FFF6E8] dark:bg-amber-500/15 flex items-center justify-center text-[#F5A623]">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Performance Insights &amp; Practice Priorities
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Evidence-based diagnostics derived strictly from your recorded evaluations
              </p>
            </div>
          </div>

          <Link
            href="/recommendations"
            className="text-xs font-bold text-[#123E63] dark:text-sky-300 hover:underline inline-flex items-center gap-1"
          >
            <span>Full Roadmap</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        {!hasSufficient && insights?.minimum_data_message ? (
          <div className="p-5 rounded-xl border border-dashed border-[#BCD3E6] dark:border-[#1E324B] bg-[#F8F9FA] dark:bg-[#0B1522] flex items-start gap-3">
            <Info className="w-5 h-5 text-[#123E63] dark:text-sky-400 shrink-0 mt-0.5" />
            <div className="space-y-2">
              <p className="text-xs font-bold text-[#202B38] dark:text-slate-100">
                More Practice Data Required
              </p>
              <p className="text-xs text-[#8993A0] dark:text-slate-400 leading-relaxed">
                {insights.minimum_data_message}
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Link
                  href="/coding"
                  className="px-3 py-1.5 rounded-lg bg-[#123E63] text-white text-[11px] font-bold hover:bg-[#0D3557] transition"
                >
                  Start Coding Practice
                </Link>
                <Link
                  href="/interview"
                  className="px-3 py-1.5 rounded-lg bg-[#F5A623] text-white text-[11px] font-bold hover:bg-[#E09212] transition"
                >
                  Launch Mock Interview
                </Link>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Strongest vs Weakest Topics Strip */}
            {(strongest.length > 0 || weakest.length > 0) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3.5 rounded-xl bg-emerald-50/50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/30">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300 uppercase mb-2">
                    <TrendingUp className="w-3.5 h-3.5" />
                    <span>Strongest Topics</span>
                  </div>
                  {strongest.length > 0 ? (
                    <div className="space-y-1.5">
                      {strongest.map((t) => (
                        <div key={t.topic} className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-[#202B38] dark:text-slate-100">{t.topic}</span>
                          <span className="font-bold text-emerald-700 dark:text-emerald-300">
                            {t.accuracy_percentage.toFixed(0)}% acc · {t.average_score.toFixed(0)}% avg
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-[11px] text-[#8993A0] dark:text-slate-400">
                      Solve problems with ≥75% accuracy to establish top strengths.
                    </p>
                  )}
                </div>

                <div className="p-3.5 rounded-xl bg-[#FFF6E8]/70 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#D97706] dark:text-amber-300 uppercase mb-2">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    <span>Areas Needing Practice</span>
                  </div>
                  {weakest.length > 0 ? (
                    <div className="space-y-1.5">
                      {weakest.map((t) => (
                        <div key={t.topic} className="flex items-center justify-between text-xs">
                          <Link
                            href={`/coding?topic=${encodeURIComponent(t.topic)}`}
                            className="font-semibold text-[#202B38] dark:text-slate-100 hover:underline"
                          >
                            {t.topic}
                          </Link>
                          <span className="font-bold text-[#D97706] dark:text-amber-300">
                            {t.accuracy_percentage.toFixed(0)}% acc · {t.average_score.toFixed(0)}% avg
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-[11px] text-[#8993A0] dark:text-slate-400">
                      No weak topics detected in this period.
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* Detailed Insight Cards */}
            {items.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {items.map((item) => (
                  <div
                    key={item.id}
                    className={`p-3.5 rounded-xl border flex flex-col justify-between gap-2 ${badgeStyle(
                      item.severity
                    )}`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="text-xs font-bold">{item.title}</span>
                        {item.metric_value && (
                          <span className="text-[10px] font-extrabold px-2 py-0.5 rounded-full bg-white/80 dark:bg-black/25">
                            {item.metric_value}
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] opacity-90 leading-relaxed">{item.description}</p>
                    </div>
                    {item.cta_label && item.cta_href && (
                      <Link
                        href={item.cta_href}
                        className="inline-flex items-center gap-1 text-[11px] font-bold hover:underline pt-1"
                      >
                        <span>{item.cta_label}</span>
                        <ArrowRight className="w-3 h-3" />
                      </Link>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Suggested Priorities */}
            {priorities.length > 0 && (
              <div className="p-3.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B]">
                <h4 className="text-[11px] font-bold text-[#202B38] dark:text-slate-200 uppercase tracking-wider mb-2">
                  Suggested Practice Priorities
                </h4>
                <ul className="space-y-1.5">
                  {priorities.map((p, idx) => (
                    <li
                      key={idx}
                      className="flex items-start gap-2 text-xs text-[#202B38] dark:text-slate-300"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#F5A623] shrink-0 mt-0.5" />
                      <span>{p}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Right 4 cols: Achievement Milestones */}
      <div className="lg:col-span-4 bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 flex items-center justify-center text-[#123E63] dark:text-sky-400">
            <Award className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
              Verified Milestones
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Earned strictly from completed records
            </p>
          </div>
        </div>

        <div className="space-y-2.5">
          {milestones.map((m) => (
            <div
              key={m.id}
              className={`p-3 rounded-xl border flex items-center justify-between gap-3 transition ${
                m.earned
                  ? "bg-emerald-50/60 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/30"
                  : "bg-[#F8F9FA] dark:bg-[#0B1522] border-[#E5E9EF] dark:border-[#1E324B] opacity-85"
              }`}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  {m.earned ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                  ) : (
                    <Flame className="w-3.5 h-3.5 text-[#8993A0] shrink-0" />
                  )}
                  <span className="text-xs font-bold text-[#202B38] dark:text-slate-100 truncate">
                    {m.title}
                  </span>
                </div>
                <p className="text-[10px] text-[#8993A0] dark:text-slate-400 mt-0.5 line-clamp-1">
                  {m.description}
                </p>
              </div>
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 ${
                  m.earned
                    ? "bg-emerald-600 text-white"
                    : "bg-white dark:bg-[#111F31] text-[#8993A0] dark:text-slate-400 border border-[#E5E9EF] dark:border-[#1E324B]"
                }`}
              >
                {m.progress_text}
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
