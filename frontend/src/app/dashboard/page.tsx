"use client";

import React, { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import MetricCards, { MetricData } from "@/components/dashboard/MetricCards";
import PerformanceFilterBar from "@/components/dashboard/PerformanceFilterBar";
import PerformanceOverviewStats from "@/components/dashboard/PerformanceOverviewStats";
import PreparationProgressChart from "@/components/dashboard/PreparationProgressChart";
import PerformanceDimensionsChart from "@/components/dashboard/PerformanceDimensionsChart";
import SkillDevelopmentChart from "@/components/dashboard/SkillDevelopmentChart";
import ReadinessSidePanel from "@/components/dashboard/ReadinessSidePanel";
import PerformanceChartsSection from "@/components/dashboard/PerformanceChartsSection";
import PerformanceInsightsSection from "@/components/dashboard/PerformanceInsightsSection";
import {
  DashboardOverviewResponse,
  DashboardAssessmentRecord,
  PeriodFilterValue,
  ProgressRangeValue,
  ChartDomainScope,
  HistoryFilterType,
} from "@/types/dashboard";
import {
  CheckCircle2,
  ExternalLink,
  FileText,
  Code2,
  Mic,
  AlertCircle,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";

const EMPTY_METRICS: MetricData = {
  atsScore: null,
  resumeQualityScore: null,
  codingSolved: 0,
  codingTotal: 0,
  codingAttempted: 0,
  codingSolveRate: 0,
  codingAccuracy: null,
  interviewCount: 0,
  interviewAvgScore: null,
  interviewTechnicalAvg: null,
  interviewCommunicationAvg: null,
  interviewVoiceFluencyAvg: null,
  readinessScore: 0,
};

export default function PerformanceDashboardPage() {
  const router = useRouter();
  const { user, isLoading: authLoading, checkAuth } = useAuth();

  useEffect(() => {
    if (!authLoading && !user) {
      router.push("/login");
    }
  }, [user, authLoading, router]);

  const [period, setPeriod] = useState<PeriodFilterValue>("all");
  const [customStartDate, setCustomStartDate] = useState<string>("");
  const [customEndDate, setCustomEndDate] = useState<string>("");
  const [calendarMonth, setCalendarMonth] = useState<string>(() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  });
  const [progressRange, setProgressRange] = useState<ProgressRangeValue>("8w");
  const [domainScope, setDomainScope] = useState<ChartDomainScope>("all");
  const [historyType, setHistoryType] = useState<HistoryFilterType>("all");
  const [historyPage, setHistoryPage] = useState<number>(1);

  const [overview, setOverview] = useState<DashboardOverviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchPerformanceData = useCallback(async () => {
    if (!user) return;
    if (period === "custom" && (!customStartDate || !customEndDate)) {
      return;
    }

    setLoading(true);
    setErrorMsg(null);
    try {
      const tzOffset = new Date().getTimezoneOffset();
      const params = new URLSearchParams();
      params.set("period", period);
      params.set("tz_offset", String(tzOffset));
      params.set("calendar_month", calendarMonth);
      params.set("range", progressRange);
      params.set("history_type", historyType);
      params.set("history_page", String(historyPage));
      params.set("history_limit", "10");

      if (period === "custom" && customStartDate && customEndDate) {
        params.set("start_date", customStartDate);
        params.set("end_date", customEndDate);
      }

      const data = await apiFetch<DashboardOverviewResponse>(
        `/dashboard/overview?${params.toString()}`
      );
      setOverview(data);
    } catch (e: unknown) {
      console.error("Dashboard overview error:", e);
      if (e instanceof ApiError && e.status === 401) {
        await checkAuth();
        router.push("/login");
        return;
      }
      const message =
        e instanceof Error
          ? e.message
          : "Unable to load dashboard analytics right now.";
      setErrorMsg(message);
    } finally {
      setLoading(false);
    }
  }, [
    user,
    period,
    customStartDate,
    customEndDate,
    calendarMonth,
    progressRange,
    historyType,
    historyPage,
    checkAuth,
    router,
  ]);

  useEffect(() => {
    if (user) {
      fetchPerformanceData();
    } else if (!authLoading) {
      setLoading(false);
    }
  }, [user, authLoading, fetchPerformanceData]);

  const handlePeriodChange = (nextPeriod: PeriodFilterValue) => {
    setPeriod(nextPeriod);
    setHistoryPage(1);
    if (nextPeriod === "custom" && (!customStartDate || !customEndDate)) {
      const now = new Date();
      const endIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(
        2,
        "0"
      )}-${String(now.getDate()).padStart(2, "0")}`;
      const start = new Date(now);
      start.setDate(start.getDate() - 29);
      const startIso = `${start.getFullYear()}-${String(
        start.getMonth() + 1
      ).padStart(2, "0")}-${String(start.getDate()).padStart(2, "0")}`;
      setCustomStartDate(startIso);
      setCustomEndDate(endIso);
    }
  };

  const handleCustomRangeApply = (start: string, end: string) => {
    setCustomStartDate(start);
    setCustomEndDate(end);
    setPeriod("custom");
    setHistoryPage(1);
  };

  const handleMonthChange = (year: number, month: number) => {
    setCalendarMonth(`${year}-${String(month).padStart(2, "0")}`);
  };

  const handleHistoryTypeChange = (nextType: HistoryFilterType) => {
    setHistoryType(nextType);
    setHistoryPage(1);
  };

  const metrics: MetricData = overview
    ? {
        atsScore: overview.metrics.ats_score,
        resumeQualityScore: overview.metrics.resume_quality_score ?? null,
        codingSolved: overview.metrics.coding_solved,
        codingTotal: overview.metrics.coding_total,
        codingAttempted: overview.metrics.coding_attempted,
        codingSolveRate: overview.metrics.coding_solve_rate,
        codingAccuracy: overview.metrics.coding_accuracy,
        interviewCount: overview.metrics.interview_count,
        interviewAvgScore: overview.metrics.interview_avg_score,
        interviewTechnicalAvg: overview.metrics.interview_technical_avg ?? null,
        interviewCommunicationAvg: overview.metrics.interview_communication_avg ?? null,
        interviewVoiceFluencyAvg: overview.metrics.interview_voice_fluency_avg ?? null,
        readinessScore: overview.metrics.readiness_score,
        atsScoreDelta: overview.metrics.ats_score_delta ?? null,
        resumeQualityDelta: overview.metrics.resume_quality_delta ?? null,
      }
    : EMPTY_METRICS;

  const isBusy = loading || authLoading;
  const history: DashboardAssessmentRecord[] = overview?.recent_history || [];
  const totalHistoryCount = overview?.history_total_count ?? history.length;
  const totalHistoryPages = overview?.history_total_pages ?? 1;
  const currentHistoryPage = overview?.history_page ?? historyPage;

  return (
    <div className="space-y-6">
      {/* Top Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
            Performance Analytics
          </h2>
          <p className="text-xs sm:text-sm text-[#8993A0] dark:text-slate-400 mt-0.5">
            Comprehensive telemetry across coding challenges, mock interviews, ATS scans, and practice streaks
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto shrink-0">
          <Link
            href="/coding"
            className="px-3.5 py-2 rounded-xl bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] text-[#123E63] dark:text-slate-200 hover:bg-[#F8F9FA] dark:hover:bg-[#172A42] text-xs font-bold transition shadow-xs whitespace-nowrap"
          >
            Solve Problems
          </Link>
          <Link
            href="/recommendations"
            className="px-4 py-2 rounded-xl bg-[#F5A623] hover:bg-[#E09212] text-white text-xs font-bold transition shadow-sm flex items-center gap-1.5 whitespace-nowrap"
          >
            <span>Improve My Score</span>
          </Link>
        </div>
      </div>

      {/* Date Filter & Scope Controls */}
      <PerformanceFilterBar
        period={period}
        customStartDate={customStartDate}
        customEndDate={customEndDate}
        domainScope={domainScope}
        filterInfo={overview?.filter_info}
        isLoading={isBusy}
        onPeriodChange={handlePeriodChange}
        onCustomRangeApply={handleCustomRangeApply}
        onDomainScopeChange={setDomainScope}
        onRefresh={fetchPerformanceData}
      />

      {/* Error banner with Retry if dashboard overview fails */}
      {errorMsg && (
        <div
          role="alert"
          className="p-4 rounded-2xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-rose-700 dark:text-rose-200 text-xs font-medium flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={fetchPerformanceData}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition self-start sm:self-auto"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* 1. Primary 4 KPI Summary Cards */}
      <MetricCards data={metrics} isLoading={loading || authLoading} />

      {/* 2. Extended 10-Metric Summary Strip */}
      <PerformanceOverviewStats
        metrics={overview?.metrics ?? null}
        isLoading={isBusy}
      />

      {/* 3. Preparation Progress + Performance Dimensions + Readiness Side Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <div className="lg:col-span-8 flex flex-col gap-6 min-w-0">
          <PreparationProgressChart
            data={overview?.progress_chart}
            isLoading={isBusy}
            activeRange={progressRange}
            onRangeChange={setProgressRange}
          />
          <PerformanceDimensionsChart
            metrics={overview?.metrics ?? null}
            isLoading={isBusy}
          />
        </div>

        <div className="lg:col-span-4 min-w-0">
          <ReadinessSidePanel
            score={metrics.readinessScore}
            atsScore={metrics.atsScore}
            resumeQualityScore={metrics.resumeQualityScore}
            codingSolveRate={metrics.codingSolveRate}
            codingAccuracy={metrics.codingAccuracy}
            interviewScore={metrics.interviewAvgScore}
            interviewCommunicationAvg={metrics.interviewCommunicationAvg}
            interviewVoiceFluencyAvg={metrics.interviewVoiceFluencyAvg}
            breakdown={overview?.metrics.readiness_breakdown}
            isLoading={isBusy}
          />
        </div>
      </div>

      {/* 4. 4-Week Skill Trajectory + Interactive Monthly Practice Calendar */}
      <SkillDevelopmentChart
        data={overview?.skill_development}
        isLoading={isBusy}
        onMonthChange={handleMonthChange}
      />

      {/* 5. Complete Graph Suite (Daily, Accuracy Trend, Weekly, Monthly, Topics, Difficulty, Comparison) */}
      <PerformanceChartsSection
        domainScope={domainScope}
        dailyData={overview?.daily_performance}
        weeklyData={overview?.weekly_performance}
        monthlyData={overview?.monthly_performance}
        topicData={overview?.topic_performance}
        difficultyData={overview?.difficulty_performance}
        languageData={overview?.language_performance}
        comparison={overview?.performance_comparison}
        interviewAnalytics={overview?.interview_analytics}
        isLoading={isBusy}
      />

      {/* 6. Intelligent Performance Insights & Milestones */}
      <PerformanceInsightsSection
        insights={overview?.insights}
        milestones={overview?.milestones}
        isLoading={isBusy}
      />

      {/* 7. Server-Filtered & Paginated Assessment History Table */}
      <section className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-5">
          <div>
            <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100 tracking-tight">
              Assessment History &amp; Records
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              {totalHistoryCount} verified evaluation record{totalHistoryCount === 1 ? "" : "s"} in selected period
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B]">
            {(
              [
                { label: "All Records", val: "all" },
                { label: "ATS & Resume", val: "ats" },
                { label: "Coding", val: "coding" },
                { label: "Interview", val: "interview" },
              ] as Array<{ label: string; val: HistoryFilterType }>
            ).map((f) => (
              <button
                key={f.val}
                type="button"
                onClick={() => handleHistoryTypeChange(f.val)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                  historyType === f.val
                    ? "bg-[#123E63] text-white shadow-xs"
                    : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          {isBusy ? (
            <div className="py-10 space-y-2 animate-pulse">
              {[1, 2, 3, 4].map((r) => (
                <div key={r} className="h-10 rounded-xl bg-slate-100 dark:bg-slate-800" />
              ))}
            </div>
          ) : history.length > 0 ? (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#E5E9EF] dark:border-[#1E324B] text-[11px] font-semibold text-[#8993A0] dark:text-slate-400 uppercase tracking-wider">
                  <th className="py-3 px-4">Assessment Type</th>
                  <th className="py-3 px-4">Details</th>
                  <th className="py-3 px-4">Date</th>
                  <th className="py-3 px-4">Score</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E9EF] dark:divide-[#1E324B] text-xs">
                {history.map((item) => (
                  <tr
                    key={`${item.type}-${item.id}`}
                    className="hover:bg-[#F8F9FA] dark:hover:bg-[#0B1522]/70 transition"
                  >
                    <td className="py-3.5 px-4 font-semibold text-[#202B38] dark:text-slate-100 flex items-center gap-2 whitespace-nowrap">
                      {(item.type === "ATS Analysis" || item.type === "Resume Quality") && (
                        <FileText className="w-4 h-4 text-[#123E63] dark:text-sky-400 shrink-0" />
                      )}
                      {item.type === "Coding Assessment" && (
                        <Code2 className="w-4 h-4 text-[#F5A623] shrink-0" />
                      )}
                      {item.type === "Mock Interview" && (
                        <Mic className="w-4 h-4 text-[#123E63] dark:text-sky-400 shrink-0" />
                      )}
                      <span>{item.type}</span>
                    </td>
                    <td className="py-3.5 px-4 text-[#8993A0] dark:text-slate-300 font-medium truncate max-w-[260px]">
                      {item.title}
                    </td>
                    <td className="py-3.5 px-4 text-[#8993A0] dark:text-slate-400 whitespace-nowrap">
                      {item.date}
                    </td>
                    <td className="py-3.5 px-4 font-bold text-[#202B38] dark:text-slate-100">
                      {item.score !== null && item.score !== undefined ? `${item.score}%` : "—"}
                    </td>
                    <td className="py-3.5 px-4">
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold whitespace-nowrap ${
                          item.status === "Completed" || item.status === "Passed"
                            ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-500/30"
                            : item.status === "In Progress" || item.status === "Pending"
                            ? "bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 border border-[#BCD3E6] dark:border-sky-500/30"
                            : "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#F5A623] border border-[#F5A623]/30"
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <Link
                        href={item.link}
                        className="inline-flex items-center gap-1 text-xs font-bold text-[#123E63] dark:text-sky-300 hover:text-[#0D3557]"
                      >
                        <span>View</span>
                        <ExternalLink className="w-3.5 h-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="py-12 text-center text-[#8993A0] dark:text-slate-400 space-y-2">
              <CheckCircle2 className="w-8 h-8 text-[#BCD3E6] mx-auto" />
              <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">
                No evaluations recorded for this filter
              </p>
              <p className="text-xs">
                Upload your resume, solve coding questions, or conduct a mock interview to populate your performance records.
              </p>
            </div>
          )}
        </div>

        {/* Pagination Controls */}
        {totalHistoryPages > 1 && (
          <div className="flex items-center justify-between pt-4 mt-4 border-t border-[#E5E9EF] dark:border-[#1E324B] text-xs">
            <span className="text-[#8993A0] dark:text-slate-400">
              Page <strong className="text-[#202B38] dark:text-slate-100">{currentHistoryPage}</strong> of{" "}
              {totalHistoryPages}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={currentHistoryPage <= 1 || isBusy}
                onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 disabled:opacity-40 hover:bg-[#F1F3F6] dark:hover:bg-slate-800 transition"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Prev</span>
              </button>
              <button
                type="button"
                disabled={currentHistoryPage >= totalHistoryPages || isBusy}
                onClick={() => setHistoryPage((p) => Math.min(totalHistoryPages, p + 1))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 disabled:opacity-40 hover:bg-[#F1F3F6] dark:hover:bg-slate-800 transition"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
