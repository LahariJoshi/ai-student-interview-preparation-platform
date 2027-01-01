"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  Calendar as CalendarIcon,
  ChevronLeft,
  ChevronRight,
  Clock,
  CheckCircle2,
  ExternalLink,
} from "lucide-react";
import { SkillDevelopmentData, CalendarActivityDay } from "@/types/dashboard";

interface SkillDevelopmentChartProps {
  data?: SkillDevelopmentData | null;
  isLoading?: boolean;
  onMonthChange?: (year: number, month: number) => void;
}

function generateSplinePath(scores: number[], isArea: boolean = false): string {
  const safeScores = [
    scores[0] ?? 0,
    scores[1] ?? 0,
    scores[2] ?? 0,
    scores[3] ?? 0,
  ];

  const toY = (val: number) => {
    const clamped = Math.max(0, Math.min(100, val));
    return 130 - (clamped / 100) * 105;
  };

  if (isArea && safeScores.every((s) => s === 0)) {
    return "M 0 130 L 400 130 L 400 130 L 0 130 Z";
  }

  const p0 = { x: 0, y: toY(safeScores[0]) };
  const p1 = { x: 133, y: toY(safeScores[1]) };
  const p2 = { x: 266, y: toY(safeScores[2]) };
  const p3 = { x: 400, y: toY(safeScores[3]) };

  const c1x = p0.x + (p1.x - p0.x) * 0.5;
  const c2x = p1.x - (p2.x - p0.x) * 0.2;
  const c3x = p1.x + (p2.x - p0.x) * 0.2;
  const c4x = p2.x - (p3.x - p1.x) * 0.2;
  const c5x = p2.x + (p3.x - p1.x) * 0.2;
  const c6x = p3.x - (p3.x - p2.x) * 0.5;

  const curve = `M ${p0.x} ${p0.y} C ${c1x} ${p0.y}, ${c2x} ${p1.y}, ${p1.x} ${p1.y} C ${c3x} ${p1.y}, ${c4x} ${p2.y}, ${p2.x} ${p2.y} C ${c5x} ${p2.y}, ${c6x} ${p3.y}, ${p3.x} ${p3.y}`;

  if (isArea) {
    return `${curve} L 400 140 L 0 140 Z`;
  }
  return curve;
}

function formatDuration(sec: number): string {
  if (!sec || sec <= 0) return "0m";
  const mins = Math.round(sec / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem > 0 ? `${hrs}h ${rem}m` : `${hrs}h`;
}

export default function SkillDevelopmentChart({
  data,
  isLoading,
  onMonthChange,
}: SkillDevelopmentChartProps) {
  const weekdays = ["S", "M", "T", "W", "T", "F", "S"];
  const [hoveredWeek, setHoveredWeek] = useState<number | null>(null);
  const [selectedDay, setSelectedDay] = useState<number | null>(null);

  const weeks = data?.weeks || [];
  const codingScores = weeks.map((w) => w.coding_proficiency);
  const interviewScores = weeks.map((w) => w.interview_fluency);

  const navyAreaPath = generateSplinePath(interviewScores, true);
  const navyLinePath = generateSplinePath(interviewScores, false);
  const orangeAreaPath = generateSplinePath(codingScores, true);
  const orangeLinePath = generateSplinePath(codingScores, false);

  const hasActivity =
    codingScores.some((s) => s > 0) || interviewScores.some((s) => s > 0);

  // Calendar info with real current year/month fallback
  const nowDate = new Date();
  const calendarInfo = data?.calendar;
  const year = calendarInfo?.year || nowDate.getFullYear();
  const month = calendarInfo?.month || nowDate.getMonth() + 1;
  const monthName =
    calendarInfo?.month_name ||
    new Date(year, month - 1, 1).toLocaleString("en-US", { month: "long" });
  const daysInMonth =
    calendarInfo?.days_in_month || new Date(year, month, 0).getDate();
  const todayDate =
    calendarInfo?.today_date ||
    `${nowDate.getFullYear()}-${String(nowDate.getMonth() + 1).padStart(2, "0")}-${String(
      nowDate.getDate()
    ).padStart(2, "0")}`;

  // Convert Python Monday=0..Sunday=6 to Sunday=0..Saturday=6
  const jsFirstWeekday = new Date(year, month - 1, 1).getDay();
  const sundayBasedFirstDay =
    calendarInfo?.first_weekday !== undefined
      ? (calendarInfo.first_weekday + 1) % 7
      : jsFirstWeekday;

  const activeDays = calendarInfo?.active_days;
  const activeMap = new Map<number, CalendarActivityDay>();
  if (activeDays) {
    activeDays.forEach((ad) => {
      activeMap.set(ad.day, ad);
    });
  }

  const latestActiveDay =
    activeDays && activeDays.length > 0 ? activeDays[activeDays.length - 1].day : null;

  // Auto-select latest active day in the month when month changes, or clear if empty
  useEffect(() => {
    setSelectedDay(latestActiveDay);
  }, [year, month, latestActiveDay]);

  const handlePrevMonth = () => {
    if (!onMonthChange) return;
    if (month === 1) onMonthChange(year - 1, 12);
    else onMonthChange(year, month - 1);
  };

  const handleNextMonth = () => {
    if (!onMonthChange) return;
    if (month === 12) onMonthChange(year + 1, 1);
    else onMonthChange(year, month + 1);
  };

  const handleJumpToday = () => {
    if (!onMonthChange) return;
    const parts = todayDate.split("-");
    if (parts.length === 3) {
      onMonthChange(Number(parts[0]), Number(parts[1]));
    } else {
      onMonthChange(nowDate.getFullYear(), nowDate.getMonth() + 1);
    }
  };

  interface DayCell {
    day: number | "";
    dateStr?: string;
    empty: boolean;
    activity?: CalendarActivityDay;
  }

  const calendarDays: DayCell[] = [];
  for (let i = 0; i < sundayBasedFirstDay; i++) {
    calendarDays.push({ day: "", empty: true });
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = `${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
    calendarDays.push({
      day: d,
      dateStr,
      empty: false,
      activity: activeMap.get(d),
    });
  }

  const selectedActivity = selectedDay ? activeMap.get(selectedDay) : undefined;
  const selectedDateStr = selectedDay
    ? `${year}-${String(month).padStart(2, "0")}-${String(selectedDay).padStart(2, "0")}`
    : null;
  const monthSummary = calendarInfo?.month_summary;

  const getIntensityClass = (act?: CalendarActivityDay, isSelected?: boolean) => {
    if (!act) {
      return isSelected
        ? "bg-[#F0F5FA] dark:bg-slate-800 text-[#123E63] dark:text-sky-300 ring-2 ring-[#123E63]/40"
        : "text-[#8993A0] dark:text-slate-400 hover:bg-[#F1F3F6] dark:hover:bg-slate-800 hover:text-[#202B38] dark:hover:text-white";
    }
    const lvl = act.intensity_level ?? 1;
    if (act.activity_type === "both") {
      return "bg-[#123E63] text-white ring-2 ring-[#F5A623] font-bold shadow-xs";
    }
    if (act.activity_type === "mock_session") {
      if (lvl >= 3) return "bg-[#09253F] text-white font-bold shadow-xs";
      if (lvl === 2) return "bg-[#123E63] text-white font-bold shadow-xs";
      return "bg-[#1B5685] text-white font-bold shadow-xs";
    }
    if (act.activity_type === "assessment_scan") {
      return "bg-emerald-600 text-white font-bold shadow-xs";
    }
    // coding_practice intensity shades
    if (lvl >= 4) return "bg-[#D97706] text-white font-bold shadow-xs";
    if (lvl === 3) return "bg-[#E09212] text-white font-bold shadow-xs";
    if (lvl === 2) return "bg-[#F5A623] text-white font-bold shadow-xs";
    return "bg-[#FBBF24] text-[#202B38] font-bold shadow-xs";
  };

  return (
    <div className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* LEFT PART: 4-Week Skill Development Wave Chart */}
      <div className="xl:col-span-6 flex flex-col justify-between">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                4-Week Skill Trajectory
              </h3>
              <p className="text-[11px] text-[#8993A0] dark:text-slate-400">
                Rolling weekly coding proficiency &amp; interview fluency
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px]">
              <span className="flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                <span className="w-2.5 h-2.5 rounded-full bg-[#F5A623]" />
                Coding
              </span>
              <span className="flex items-center gap-1.5 font-semibold text-[#202B38] dark:text-slate-200">
                <span className="w-2.5 h-2.5 rounded-full bg-[#123E63] dark:bg-sky-400" />
                Interview
              </span>
            </div>
          </div>

          {/* Dynamic Dual Smooth Wave Chart */}
          <div className="relative w-full h-[155px] mt-2 flex">
            <div className="flex flex-col justify-between h-full text-[9px] text-[#8993A0] dark:text-slate-500 pr-2 py-2 select-none">
              <span>100%</span>
              <span>50%</span>
              <span>0%</span>
            </div>

            <div className="relative flex-1 h-full">
              {isLoading ? (
                <div className="w-full h-full flex items-center justify-center text-xs text-[#8993A0] dark:text-slate-400 animate-pulse">
                  Computing skill curves...
                </div>
              ) : (
                <svg
                  className="w-full h-full overflow-visible"
                  viewBox="0 0 400 140"
                  preserveAspectRatio="none"
                >
                  <defs>
                    <linearGradient id="navyWaveGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#123E63" stopOpacity="0.4" />
                      <stop offset="100%" stopColor="#123E63" stopOpacity="0.0" />
                    </linearGradient>
                    <linearGradient id="orangeWaveGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#F5A623" stopOpacity="0.5" />
                      <stop offset="100%" stopColor="#F5A623" stopOpacity="0.03" />
                    </linearGradient>
                  </defs>

                  <line x1="0" y1="25" x2="400" y2="25" stroke="currentColor" className="text-[#E5E9EF] dark:text-[#1E324B]" strokeDasharray="3 3" />
                  <line x1="0" y1="77.5" x2="400" y2="77.5" stroke="currentColor" className="text-[#E5E9EF] dark:text-[#1E324B]" strokeDasharray="3 3" />
                  <line x1="0" y1="130" x2="400" y2="130" stroke="currentColor" className="text-[#CBD5E1] dark:text-slate-600" />

                  <path d={navyAreaPath} fill="url(#navyWaveGrad)" className="transition-all duration-700" />
                  <path d={navyLinePath} fill="none" stroke="currentColor" strokeWidth="2.5" className="text-[#123E63] dark:text-sky-400 transition-all duration-700" />
                  <path d={orangeAreaPath} fill="url(#orangeWaveGrad)" className="transition-all duration-700" />
                  <path d={orangeLinePath} fill="none" stroke="#F5A623" strokeWidth="2.5" className="transition-all duration-700" />

                  {hasActivity &&
                    [0, 1, 2, 3].map((idx) => {
                      const x = idx === 0 ? 0 : idx === 1 ? 133 : idx === 2 ? 266 : 400;
                      const toY = (val: number) => 130 - (Math.max(0, Math.min(100, val)) / 100) * 105;
                      const cVal = codingScores[idx] ?? 0;
                      const iVal = interviewScores[idx] ?? 0;
                      const r = hoveredWeek === idx ? 5.5 : 3.5;
                      return (
                        <g key={idx}>
                          <circle cx={x} cy={toY(iVal)} r={r} fill="currentColor" className="text-[#123E63] dark:text-sky-400" />
                          <circle cx={x} cy={toY(cVal)} r={r} fill="#F5A623" />
                        </g>
                      );
                    })}
                </svg>
              )}
            </div>
          </div>

          {/* Interactive Weekly Chips */}
          <div className="grid grid-cols-4 gap-2 mt-3 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
            {(weeks.length > 0
              ? weeks
              : [1, 2, 3, 4].map((n) => ({
                  label: `Week ${n}`,
                  week_start: "",
                  week_end: "",
                  coding_proficiency: 0,
                  interview_fluency: 0,
                  coding_count: 0,
                  interview_count: 0,
                }))
            ).map((w, i) => (
              <button
                key={i}
                type="button"
                onMouseEnter={() => setHoveredWeek(i)}
                onMouseLeave={() => setHoveredWeek(null)}
                onFocus={() => setHoveredWeek(i)}
                onBlur={() => setHoveredWeek(null)}
                className={`text-left p-2 rounded-xl border transition ${
                  hoveredWeek === i
                    ? "bg-[#F0F5FA] dark:bg-[#172A42] border-[#123E63]/30"
                    : "bg-[#F8F9FA] dark:bg-[#0B1522] border-[#E5E9EF] dark:border-[#1E324B]"
                }`}
              >
                <div className="text-[10px] font-bold text-[#8993A0] dark:text-slate-400">{w.label}</div>
                <div className="text-[11px] font-bold text-[#202B38] dark:text-slate-100 mt-0.5">
                  C: {w.coding_proficiency.toFixed(0)}% · I: {w.interview_fluency.toFixed(0)}%
                </div>
                <div className="text-[9px] text-[#8993A0] dark:text-slate-400">
                  {w.coding_count} sub · {w.interview_count} int
                </div>
              </button>
            ))}
          </div>
        </div>

        {!hasActivity && !isLoading && (
          <p className="text-[11px] text-[#8993A0] dark:text-slate-400 mt-3 text-center italic">
            No weekly activity recorded yet. Solve coding problems or complete mock interviews to plot your skill trend.
          </p>
        )}
      </div>

      {/* RIGHT PART: Interactive Monthly Activity Calendar + Day Inspector */}
      <div className="xl:col-span-6 xl:border-l xl:border-[#E5E9EF] dark:xl:border-[#1E324B] xl:pl-6 flex flex-col justify-between space-y-3">
        {/* Calendar Header & Month Navigation */}
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-bold text-[#202B38] dark:text-slate-100">
            <CalendarIcon className="w-4 h-4 text-[#123E63] dark:text-sky-400" />
            <span>Practice Activity Calendar</span>
          </div>

          <div className="flex items-center gap-1.5">
            {onMonthChange && (
              <button
                type="button"
                onClick={handleJumpToday}
                className="px-2 py-1 rounded-lg text-[10px] font-bold bg-[#F1F3F6] dark:bg-[#0B1522] text-[#123E63] dark:text-sky-300 hover:bg-[#DCE8F2] dark:hover:bg-slate-800 transition"
              >
                Today
              </button>
            )}
            <button
              type="button"
              onClick={handlePrevMonth}
              disabled={!onMonthChange}
              aria-label="Previous Month"
              className="p-1 rounded-lg border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 hover:bg-[#F1F3F6] dark:hover:bg-slate-800 disabled:opacity-40 transition"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <span className="text-xs font-bold text-[#202B38] dark:text-slate-100 min-w-[105px] text-center">
              {monthName} {year}
            </span>
            <button
              type="button"
              onClick={handleNextMonth}
              disabled={!onMonthChange}
              aria-label="Next Month"
              className="p-1 rounded-lg border border-[#E5E9EF] dark:border-[#1E324B] text-[#202B38] dark:text-slate-200 hover:bg-[#F1F3F6] dark:hover:bg-slate-800 disabled:opacity-40 transition"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Days of Week Header */}
        <div className="grid grid-cols-7 text-center text-[10px] font-bold text-[#8993A0] dark:text-slate-400">
          {weekdays.map((w, i) => (
            <span key={i}>{w}</span>
          ))}
        </div>

        {/* Days Grid */}
        <div className="grid grid-cols-7 gap-1 text-center text-[11px]">
          {calendarDays.map((item, idx) => {
            if (item.empty) {
              return <span key={idx} className="h-7" />;
            }

            const act = item.activity;
            const isToday = item.dateStr === todayDate;
            const isSelected = selectedDay === item.day;
            const titleText = act
              ? `${item.dateStr}: ${act.total_activities ?? act.coding_count + act.interview_count} activity(s) · Attempts: ${
                  act.attempts_count ?? 0
                } · Correct: ${act.correct_count ?? 0}${
                  act.accuracy_percentage !== null && act.accuracy_percentage !== undefined
                    ? ` (${act.accuracy_percentage}%)`
                    : ""
                }`
              : `${item.dateStr}: No recorded activity`;

            return (
              <div key={idx} className="flex justify-center items-center">
                <button
                  type="button"
                  onClick={() => setSelectedDay(item.day as number)}
                  title={titleText}
                  aria-label={titleText}
                  className={`w-7 h-7 rounded-lg flex items-center justify-center transition relative ${getIntensityClass(
                    act,
                    isSelected
                  )} ${isToday ? "ring-2 ring-emerald-500 ring-offset-1 dark:ring-offset-[#111F31]" : ""} ${
                    isSelected && act ? "scale-105 shadow-md" : ""
                  }`}
                >
                  <span>{item.day}</span>
                </button>
              </div>
            );
          })}
        </div>

        {/* Legend & Month Totals */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#8993A0] dark:text-slate-400 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#F5A623]" /> Coding
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#123E63]" /> Interview
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#123E63] ring-1 ring-[#F5A623]" /> Both
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-sm bg-emerald-600" /> ATS/Resume
            </span>
          </div>
          {monthSummary && (
            <span className="font-semibold text-[#202B38] dark:text-slate-200">
              {monthSummary.active_days_count} active day{monthSummary.active_days_count === 1 ? "" : "s"} ·{" "}
              {monthSummary.total_activities} total
            </span>
          )}
        </div>

        {/* Selected Day Activity Inspector */}
        <div className="rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border border-[#E5E9EF] dark:border-[#1E324B] p-3 text-xs">
          {selectedActivity ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-[#202B38] dark:text-slate-100">
                  {selectedActivity.date}
                </span>
                <div className="flex flex-wrap items-center gap-2 text-[10px]">
                  <span className="px-2 py-0.5 rounded-full bg-white dark:bg-[#111F31] border border-[#E5E9EF] dark:border-[#1E324B] font-semibold text-[#202B38] dark:text-slate-200">
                    {selectedActivity.attempts_count ?? 0} attempts
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-semibold">
                    {selectedActivity.correct_count ?? 0} correct
                  </span>
                  {selectedActivity.accuracy_percentage !== null &&
                    selectedActivity.accuracy_percentage !== undefined && (
                      <span className="px-2 py-0.5 rounded-full bg-[#FFF6E8] dark:bg-amber-500/15 text-[#D97706] dark:text-amber-300 font-bold">
                        {selectedActivity.accuracy_percentage}% acc
                      </span>
                    )}
                  {(selectedActivity.practice_time_seconds ?? 0) > 0 && (
                    <span className="inline-flex items-center gap-1 text-[#8993A0] dark:text-slate-400">
                      <Clock className="w-3 h-3" />
                      {formatDuration(selectedActivity.practice_time_seconds ?? 0)}
                    </span>
                  )}
                </div>
              </div>

              {selectedActivity.activities && selectedActivity.activities.length > 0 && (
                <div className="space-y-1 max-h-24 overflow-y-auto pr-1">
                  {selectedActivity.activities.slice(0, 4).map((item) => (
                    <Link
                      key={item.id}
                      href={item.link}
                      className="flex items-center justify-between gap-2 text-[11px] py-1 px-2 rounded-lg hover:bg-white dark:hover:bg-[#111F31] transition"
                    >
                      <span className="truncate font-medium text-[#202B38] dark:text-slate-200">
                        {item.title}
                      </span>
                      <span className="shrink-0 flex items-center gap-1.5 text-[10px] font-bold text-[#123E63] dark:text-sky-300">
                        {item.score !== null ? `${item.score}%` : item.status}
                        <ExternalLink className="w-2.5 h-2.5" />
                      </span>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center justify-between text-[11px] text-[#8993A0] dark:text-slate-400">
              <span>
                {selectedDateStr
                  ? `${selectedDateStr}: No verified practice activity recorded.`
                  : monthSummary && monthSummary.active_days_count === 0
                  ? `No practice activity recorded in ${monthName} ${year}.`
                  : "Select any highlighted date to inspect daily attempts and scores."}
              </span>
              <CheckCircle2 className="w-3.5 h-3.5 text-[#BCD3E6] shrink-0" />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
