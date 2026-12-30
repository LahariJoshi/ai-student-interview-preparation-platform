"use client";

import React, { useState } from "react";
import { CalendarRange, RefreshCw, Filter } from "lucide-react";
import {
  PeriodFilterValue,
  ChartDomainScope,
  FilterInfo,
} from "@/types/dashboard";

interface PerformanceFilterBarProps {
  period: PeriodFilterValue;
  customStartDate: string;
  customEndDate: string;
  domainScope: ChartDomainScope;
  filterInfo?: FilterInfo;
  isLoading: boolean;
  onPeriodChange: (period: PeriodFilterValue) => void;
  onCustomRangeApply: (startDate: string, endDate: string) => void;
  onDomainScopeChange: (scope: ChartDomainScope) => void;
  onRefresh: () => void;
}

const PERIOD_OPTIONS: Array<{ label: string; value: PeriodFilterValue }> = [
  { label: "All Time", value: "all" },
  { label: "Today", value: "today" },
  { label: "Last 7 Days", value: "7d" },
  { label: "Last 30 Days", value: "30d" },
  { label: "Last 90 Days", value: "90d" },
  { label: "This Week", value: "this_week" },
  { label: "This Month", value: "this_month" },
  { label: "This Year", value: "this_year" },
  { label: "Custom", value: "custom" },
];

export default function PerformanceFilterBar({
  period,
  customStartDate,
  customEndDate,
  domainScope,
  filterInfo,
  isLoading,
  onPeriodChange,
  onCustomRangeApply,
  onDomainScopeChange,
  onRefresh,
}: PerformanceFilterBarProps) {
  const [draftStart, setDraftStart] = useState(customStartDate);
  const [draftEnd, setDraftEnd] = useState(customEndDate);
  const [rangeError, setRangeError] = useState<string | null>(null);

  const handleApplyCustom = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftStart || !draftEnd) {
      setRangeError("Select both start and end dates.");
      return;
    }
    if (draftStart > draftEnd) {
      setRangeError("Start date cannot be after end date.");
      return;
    }
    setRangeError(null);
    onCustomRangeApply(draftStart, draftEnd);
  };

  return (
    <div className="bg-white dark:bg-[#111F31] rounded-2xl p-4 sm:p-5 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-3">
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        {/* Period Filter Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[#8993A0] dark:text-slate-400 uppercase tracking-wider mr-1.5">
            <CalendarRange className="w-3.5 h-3.5 text-[#123E63] dark:text-sky-400" />
            <span>Period:</span>
          </span>
          {PERIOD_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => onPeriodChange(opt.value)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                period === opt.value
                  ? "bg-[#123E63] text-white shadow-xs"
                  : "bg-[#F1F3F6] dark:bg-[#0B1522] text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {/* Right Controls: Chart Scope & Refresh */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B]">
            <span className="px-2 text-[10px] font-bold text-[#8993A0] dark:text-slate-400 uppercase hidden sm:inline-flex items-center gap-1">
              <Filter className="w-3 h-3" />
              Charts:
            </span>
            {(
              [
                { label: "All Activity", value: "all" },
                { label: "Coding", value: "coding" },
                { label: "Interviews", value: "interview" },
              ] as Array<{ label: string; value: ChartDomainScope }>
            ).map((s) => (
              <button
                key={s.value}
                type="button"
                onClick={() => onDomainScopeChange(s.value)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition ${
                  domainScope === s.value
                    ? "bg-white dark:bg-[#172A42] text-[#123E63] dark:text-sky-300 shadow-xs"
                    : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] hover:bg-[#E5E9EF] dark:hover:bg-slate-800 border border-[#E5E9EF] dark:border-[#1E324B] text-xs font-semibold text-[#202B38] dark:text-slate-200 transition disabled:opacity-50"
            title="Refresh performance metrics"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Custom Date Range Picker */}
      {period === "custom" && (
        <form
          onSubmit={handleApplyCustom}
          className="flex flex-wrap items-end gap-3 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]"
        >
          <div>
            <label
              htmlFor="perf-start-date"
              className="block text-[10px] font-bold text-[#8993A0] dark:text-slate-400 uppercase mb-1"
            >
              Start Date
            </label>
            <input
              id="perf-start-date"
              type="date"
              value={draftStart}
              onChange={(e) => setDraftStart(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8F9FA] dark:bg-[#0B1522] text-xs font-medium text-[#202B38] dark:text-slate-100"
            />
          </div>
          <div>
            <label
              htmlFor="perf-end-date"
              className="block text-[10px] font-bold text-[#8993A0] dark:text-slate-400 uppercase mb-1"
            >
              End Date
            </label>
            <input
              id="perf-end-date"
              type="date"
              value={draftEnd}
              onChange={(e) => setDraftEnd(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-[#F8F9FA] dark:bg-[#0B1522] text-xs font-medium text-[#202B38] dark:text-slate-100"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-1.5 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold transition shadow-xs"
          >
            Apply Range
          </button>
          {rangeError && (
            <span className="text-xs font-semibold text-rose-600 dark:text-rose-400">
              {rangeError}
            </span>
          )}
        </form>
      )}

      {/* Active Window Summary Tag */}
      {filterInfo && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8993A0] dark:text-slate-400 pt-1">
          <span>
            Showing data for:{" "}
            <strong className="text-[#202B38] dark:text-slate-200">{filterInfo.label}</strong>
            {filterInfo.start_date && filterInfo.end_date
              ? ` (${filterInfo.start_date} to ${filterInfo.end_date})`
              : ""}
          </span>
          <span>All metrics computed directly from PostgreSQL records</span>
        </div>
      )}
    </div>
  );
}
