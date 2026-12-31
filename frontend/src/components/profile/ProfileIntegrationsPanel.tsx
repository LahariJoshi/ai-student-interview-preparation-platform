"use client";

import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Award,
  BarChart2,
  Code2,
  Compass,
  FileText,
  Flame,
  Mic,
  Target,
  Upload,
} from "lucide-react";
import type { ProfilePerformanceSummary, ProfileResumeSummary } from "@/types/profile";

interface Props {
  resumeSummary: ProfileResumeSummary;
  performanceSummary: ProfilePerformanceSummary;
}

export default function ProfileIntegrationsPanel({
  resumeSummary,
  performanceSummary,
}: Props) {
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* Resume & ATS Integration Card */}
      <div className="xl:col-span-5 custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 flex flex-col justify-between space-y-5">
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-[#123E63]/10 dark:bg-[#1E3A5F] text-[#123E63] dark:text-amber-300 flex items-center justify-center">
                <FileText className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                  Resume & ATS Integration
                </h3>
                <p className="text-xs text-[#8993A0] dark:text-slate-400">
                  Live sync from your Resume & ATS records
                </p>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-slate-100 dark:bg-[#0D1A2B] text-[#123E63] dark:text-slate-200 border border-[#E5E9EF] dark:border-[#1E324B]">
              {resumeSummary.total_resumes} uploaded
            </span>
          </div>

          {!resumeSummary.has_resume ? (
            <div className="p-4 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-dashed border-[#CBD5E1] dark:border-[#1E324B] text-center space-y-2.5">
              <p className="text-sm font-semibold text-[#202B38] dark:text-slate-100">
                No Resume Uploaded Yet
              </p>
              <p className="text-xs text-[#64748B] dark:text-slate-400">
                Upload your resume to see Resume Quality, ATS match scores, and missing skill gaps here.
              </p>
              <Link
                href="/resume"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#123E63] text-white text-xs font-semibold hover:bg-[#0D3557]"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>Upload Resume</span>
              </Link>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] space-y-1">
                <p className="text-xs font-semibold text-[#64748B] dark:text-slate-400">
                  Latest Active Resume
                </p>
                <p className="text-sm font-bold text-[#202B38] dark:text-slate-100 truncate">
                  {resumeSummary.latest_filename}
                </p>
                <p className="text-[11px] text-[#64748B] dark:text-slate-400">
                  Verification: <span className="font-semibold capitalize">{resumeSummary.verification_status || "pending"}</span>
                  {resumeSummary.latest_ats_job_title && ` • Last JD: ${resumeSummary.latest_ats_job_title}`}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="p-3.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-white dark:bg-[#0D1A2B]">
                  <p className="text-[11px] font-semibold text-[#8993A0] uppercase">Latest ATS Score</p>
                  <p className="text-2xl font-bold text-[#123E63] dark:text-amber-300 mt-1">
                    {resumeSummary.latest_ats_score !== null && resumeSummary.latest_ats_score !== undefined
                      ? `${resumeSummary.latest_ats_score}%`
                      : "—"}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-white dark:bg-[#0D1A2B]">
                  <p className="text-[11px] font-semibold text-[#8993A0] uppercase">Resume Quality</p>
                  <p className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
                    {resumeSummary.latest_resume_quality_score !== null &&
                    resumeSummary.latest_resume_quality_score !== undefined
                      ? `${resumeSummary.latest_resume_quality_score}%`
                      : "—"}
                  </p>
                </div>
              </div>

              {resumeSummary.missing_skills.length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-[#202B38] dark:text-slate-200">
                    Missing Skills from Latest ATS Scan
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {resumeSummary.missing_skills.slice(0, 8).map((skill) => (
                      <span
                        key={skill}
                        className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-amber-50 dark:bg-amber-900/25 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800/40"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap gap-2.5 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
          <Link
            href="/resume"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold transition"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>{resumeSummary.has_resume ? "Replace / Manage Resume" : "Upload Resume"}</span>
          </Link>
          <Link
            href="/ats"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] hover:bg-slate-50 dark:hover:bg-[#172A42] text-xs font-semibold text-[#202B38] dark:text-slate-200 transition"
          >
            <span>Open ATS Analyzer</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Learning & Performance Telemetry */}
      <div className="xl:col-span-7 custom-card dark:bg-[#111F31] dark:border-[#1E324B] p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E9EF] dark:border-[#1E324B] pb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#F5A623]/15 text-[#B45309] dark:text-[#F5A623] flex items-center justify-center">
              <BarChart2 className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-[#202B38] dark:text-slate-100">
                Learning & Performance Snapshot
              </h3>
              <p className="text-xs text-[#8993A0] dark:text-slate-400">
                Verified real-time database telemetry reconciled with Dashboard & Recommendations
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20">
            <Flame className="w-3.5 h-3.5 text-[#F5A623]" />
            <span>{performanceSummary.current_streak_days} day streak</span>
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
              <Code2 className="w-3.5 h-3.5 text-[#123E63] dark:text-amber-300" />
              <span>Coding Solved</span>
            </div>
            <p className="text-xl font-bold text-[#202B38] dark:text-slate-100 mt-1">
              {performanceSummary.coding_solved}
              <span className="text-xs font-normal text-[#8993A0]"> / {performanceSummary.coding_total}</span>
            </p>
            <p className="text-[11px] text-[#64748B] dark:text-slate-400">
              {performanceSummary.coding_attempted} attempted •{" "}
              {performanceSummary.coding_accuracy !== null &&
              performanceSummary.coding_accuracy !== undefined
                ? `${performanceSummary.coding_accuracy.toFixed(1)}% accuracy`
                : "No attempts yet"}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
              <Mic className="w-3.5 h-3.5 text-[#123E63] dark:text-amber-300" />
              <span>Mock Interviews</span>
            </div>
            <p className="text-xl font-bold text-[#202B38] dark:text-slate-100 mt-1">
              {performanceSummary.interview_count}
            </p>
            <p className="text-[11px] text-[#64748B] dark:text-slate-400">
              {performanceSummary.interview_avg_score !== null &&
              performanceSummary.interview_avg_score !== undefined
                ? `Avg score ${performanceSummary.interview_avg_score.toFixed(1)}%`
                : "No sessions yet"}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
              <Compass className="w-3.5 h-3.5 text-[#123E63] dark:text-amber-300" />
              <span>Learning Progress</span>
            </div>
            <p className="text-xl font-bold text-[#202B38] dark:text-slate-100 mt-1">
              {performanceSummary.overall_learning_progress_pct.toFixed(0)}%
            </p>
            <p className="text-[11px] text-[#64748B] dark:text-slate-400">
              {performanceSummary.recommendations_completed} of {performanceSummary.recommendations_total} topics done
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B]">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
              <Target className="w-3.5 h-3.5 text-[#F5A623]" />
              <span>Readiness Score</span>
            </div>
            <p className="text-xl font-bold text-[#123E63] dark:text-amber-300 mt-1">
              {performanceSummary.readiness_score.toFixed(1)}%
            </p>
            <p className="text-[11px] text-[#64748B] dark:text-slate-400">
              Overall readiness index
            </p>
          </div>
        </div>

        {/* Skill Development Progress */}
        {performanceSummary.skill_progress.length > 0 && (
          <div className="space-y-2.5">
            <h4 className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
              Top Skill & Topic Progress
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {performanceSummary.skill_progress.map((skill) => (
                <div
                  key={skill.topic_name}
                  className="p-3 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] bg-white dark:bg-[#0D1A2B] space-y-1.5"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-[#202B38] dark:text-slate-100 truncate">
                      {skill.topic_name}
                    </span>
                    <span className="font-bold text-[#123E63] dark:text-amber-300 shrink-0">
                      {skill.completion_progress_pct.toFixed(0)}%
                    </span>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#123E63] dark:bg-[#F5A623]"
                      style={{ width: `${Math.min(100, Math.max(0, skill.completion_progress_pct))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Recent Learning Milestones */}
        {performanceSummary.recent_achievements.length > 0 && (
          <div className="space-y-2">
            <h4 className="text-xs font-bold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
              Recent Platform Achievements
            </h4>
            <div className="flex flex-wrap gap-2">
              {performanceSummary.recent_achievements.map((m) => (
                <div
                  key={m.milestone_key}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/40 text-xs"
                >
                  <Award className="w-3.5 h-3.5 text-[#F5A623]" />
                  <span className="font-semibold text-[#202B38] dark:text-slate-100">{m.title}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-2.5 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#123E63] hover:bg-[#0D3557] text-white text-xs font-semibold transition"
          >
            <span>Full Performance Analytics</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
          <Link
            href="/recommendations"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] hover:bg-slate-50 dark:hover:bg-[#172A42] text-xs font-semibold text-[#202B38] dark:text-slate-200 transition"
          >
            <span>Learning Roadmap</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
