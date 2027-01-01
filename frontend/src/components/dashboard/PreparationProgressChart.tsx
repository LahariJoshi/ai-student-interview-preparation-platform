"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ProgressChartData, ProgressRangeValue } from "@/types/dashboard";

interface BarDataPoint {
  label: string;
  periodStart: string;
  periodEnd: string;
  codingPct: number;
  interviewPct: number;
  peak?: boolean;
  peakValue?: string;
  codingCount: number;
  interviewCount: number;
}

interface PreparationProgressChartProps {
  data?: ProgressChartData | null;
  isLoading?: boolean;
  activeRange?: ProgressRangeValue;
  onRangeChange?: (range: ProgressRangeValue) => void;
  onCheckNow?: () => void;
}

export default function PreparationProgressChart({
  data,
  isLoading,
  activeRange = "8w",
  onRangeChange,
  onCheckNow,
}: PreparationProgressChartProps) {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const barData: BarDataPoint[] =
    data && data.periods && data.periods.length > 0
      ? data.periods.map((p) => {
          const codingPct = p.coding_pct !== undefined ? p.coding_pct : Math.min(100, Math.round(p.coding_score * 20) / 10);
          const interviewPct =
            p.interview_pct !== undefined ? p.interview_pct : Math.min(100, Math.round(p.interview_score * 20) / 10);
          const avgCombined = Math.round(((codingPct + interviewPct) / 2) * 10) / 10;
          return {
            label: p.label,
            periodStart: p.period_start,
            periodEnd: p.period_end,
            codingPct,
            interviewPct,
            peak: p.peak,
            peakValue: `Peak ${avgCombined}%`,
            codingCount: p.coding_submissions_count,
            interviewCount: p.interview_sessions_count,
          };
        })
      : Array.from({ length: 8 }, (_, idx) => ({
          label: `W${idx + 1}`,
          periodStart: "",
          periodEnd: "",
          codingPct: 0,
          interviewPct: 0,
          codingCount: 0,
          interviewCount: 0,
        }));

  const yTicks = [100, 75, 50, 25, 0];
  const hasAnyActivity = barData.some((b) => b.codingPct > 0 || b.interviewPct > 0);

  return (
    <div className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col justify-between">
      {/* Top Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <h3 className="text-base sm:text-lg font-bold text-[#202B38] dark:text-slate-100 tracking-tight">
            Preparation Progress Comparison
          </h3>
          <p className="text-xs text-[#8993A0] dark:text-slate-400">
            Average coding proficiency vs mock interview score (0–100%, deduplicated per problem)
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          {onRangeChange ? (
            <div className="inline-flex items-center bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B]">
              {(
                [
                  { label: "4W", val: "4w" },
                  { label: "8W", val: "8w" },
                  { label: "6M", val: "6m" },
                  { label: "All", val: "all" },
                ] as Array<{ label: string; val: ProgressRangeValue }>
              ).map((r) => (
                <button
                  key={r.val}
                  type="button"
                  onClick={() => onRangeChange(r.val)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition ${
                    activeRange === r.val
                      ? "bg-[#123E63] text-white shadow-xs"
                      : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
          ) : (
            <Link
              href="/coding"
              onClick={onCheckNow}
              className="px-4 py-1.5 rounded-full bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-semibold shadow-sm transition-all flex items-center gap-1"
            >
              <span>Practice Coding</span>
            </Link>
          )}
        </div>
      </div>

      {/* Main Chart Area */}
      <div className="relative w-full pt-5 pb-2">
        {isLoading ? (
          <div className="h-[210px] flex items-center justify-center text-xs text-[#8993A0] dark:text-slate-400 animate-pulse">
            Loading assessment telemetry...
          </div>
        ) : (
          <div className="flex items-start">
            {/* Y-Axis Labels (including 0%) */}
            <div className="flex flex-col justify-between h-[210px] text-[10px] text-[#8993A0] dark:text-slate-400 pr-3 select-none pb-6 text-right min-w-[34px]">
              {yTicks.map((tick) => (
                <span key={tick}>{tick}%</span>
              ))}
            </div>

            {/* Chart Graphic Area */}
            <div className="relative flex-1 h-[210px] pb-6 flex flex-col justify-between min-w-0">
              {/* Background Grid Lines */}
              <div className="absolute inset-x-0 top-0 bottom-6 flex flex-col justify-between pointer-events-none">
                {yTicks.map((tick) => (
                  <div
                    key={tick}
                    className={`w-full border-b ${
                      tick === 0
                        ? "border-[#CBD5E1] dark:border-slate-600"
                        : "border-[#E5E9EF] dark:border-[#1E324B] opacity-75"
                    }`}
                  />
                ))}
              </div>

              {/* Bars Container */}
              <div className="relative z-10 h-full flex items-end justify-between px-1 sm:px-4">
                {barData.map((item, idx) => {
                  const navyHeight = Math.min(100, Math.max(0, item.codingPct));
                  const orangeHeight = Math.min(100, Math.max(0, item.interviewPct));
                  const isHovered = hoveredIndex === idx;
                  const tooltipAlign =
                    idx === 0
                      ? "left-0 items-start"
                      : idx === barData.length - 1
                      ? "right-0 items-end"
                      : "items-center";

                  return (
                    <div
                      key={`${item.label}-${idx}`}
                      className="relative flex flex-col items-center h-full justify-end group cursor-pointer flex-1 focus:outline-none"
                      onMouseEnter={() => setHoveredIndex(idx)}
                      onMouseLeave={() => setHoveredIndex(null)}
                      onFocus={() => setHoveredIndex(idx)}
                      onBlur={() => setHoveredIndex(null)}
                      tabIndex={0}
                      aria-label={`${item.label}: Coding ${item.codingPct}%, Interview ${item.interviewPct}%`}
                    >
                      {/* Hover Tooltip or Peak Banner */}
                      {(item.peak || isHovered) && (
                        <div className={`absolute -top-8 z-20 flex flex-col pointer-events-none ${tooltipAlign}`}>
                          <div className="bg-[#09253F] dark:bg-slate-900 border border-[#1E5685]/50 text-white text-[10px] font-bold px-2.5 py-1 rounded-lg shadow-md whitespace-nowrap">
                            {isHovered
                              ? `${item.label}: Coding ${item.codingPct}% (${item.codingCount}) · Mock ${item.interviewPct}% (${item.interviewCount})`
                              : item.peakValue}
                          </div>
                          <div className="w-0 h-0 mx-auto border-x-4 border-x-transparent border-t-4 border-t-[#09253F] dark:border-t-slate-900" />
                        </div>
                      )}

                      {/* Bars pair */}
                      <div className="flex items-end gap-1 sm:gap-1.5 h-full">
                        <div
                          style={{ height: `${navyHeight > 0 ? Math.max(navyHeight, 3) : 0}%` }}
                          className={`w-2.5 sm:w-3.5 md:w-4 bg-[#123E63] dark:bg-sky-400 rounded-t-sm transition-all duration-300 ${
                            isHovered ? "brightness-125" : ""
                          }`}
                        />
                        <div
                          style={{ height: `${orangeHeight > 0 ? Math.max(orangeHeight, 3) : 0}%` }}
                          className={`w-2.5 sm:w-3.5 md:w-4 bg-[#F5A623] rounded-t-sm transition-all duration-300 ${
                            isHovered ? "brightness-110" : ""
                          }`}
                        />
                      </div>

                      <span className="absolute -bottom-5 text-[10px] font-semibold text-[#8993A0] dark:text-slate-400 uppercase group-hover:text-[#123E63] dark:group-hover:text-sky-300">
                        {item.label}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Desktop Legend */}
            <div className="hidden sm:flex flex-col gap-2.5 pl-4 justify-center text-[11px] text-[#8993A0] dark:text-slate-400 shrink-0 border-l border-[#E5E9EF] dark:border-[#1E324B] my-auto">
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-sm bg-[#123E63] dark:bg-sky-400 shadow-sm" />
                <span className="font-semibold text-[#202B38] dark:text-slate-200">Coding</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-sm bg-[#F5A623] shadow-sm" />
                <span className="font-semibold text-[#202B38] dark:text-slate-200">Mock Interview</span>
              </div>
            </div>
          </div>
        )}

        {/* Mobile Legend */}
        {!isLoading && (
          <div className="flex sm:hidden items-center justify-center gap-5 pt-3 text-[11px]">
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#123E63] dark:bg-sky-400" />
              <span className="font-semibold text-[#202B38] dark:text-slate-200">Coding</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#F5A623]" />
              <span className="font-semibold text-[#202B38] dark:text-slate-200">Mock Interview</span>
            </div>
          </div>
        )}

        {!hasAnyActivity && !isLoading && (
          <p className="text-center text-[11px] text-[#8993A0] dark:text-slate-400 mt-4 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
            No coding or interview assessments recorded in this range yet.
          </p>
        )}
      </div>
    </div>
  );
}
