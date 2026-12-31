"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/api";
import {
  Sparkles,
  History,
  ArrowRight,
  Award,
  Calendar,
  Clock,
  Briefcase,
  Play,
  RotateCcw,
  AlertCircle,
  TrendingUp,
} from "lucide-react";
import { InterviewHistoryResponse, InterviewSessionListItem } from "@/types/interview";

export default function InterviewHistoryPage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuth();

  const [history, setHistory] = useState<InterviewHistoryResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "completed" | "in_progress">("all");

  const fetchHistory = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const data = await apiFetch<InterviewHistoryResponse>("/interviews/history");
      setHistory(data);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to load interview history.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && !user) {
      router.push("/login");
      return;
    }

    if (user) {
      fetchHistory();
    }
  }, [user, authLoading, fetchHistory, router]);

  if (authLoading || isLoading) {
    return (
      <div className="py-24 text-center text-[#8993A0]">
        <div className="w-8 h-8 border-3 border-[#123E63] border-t-transparent rounded-full animate-spin mx-auto mb-3" />
        <p className="text-sm font-medium">Retrieving your mock interview history...</p>
      </div>
    );
  }

  const getScoreBadgeColor = (score?: number | null) => {
    if (score === null || score === undefined) return "text-[#8993A0] border-[#E5E9EF] bg-[#F1F3F6]";
    if (score >= 80) return "text-emerald-700 border-emerald-200 bg-emerald-50";
    if (score >= 60) return "text-[#123E63] border-blue-200 bg-blue-50";
    return "text-amber-700 border-amber-200 bg-amber-50";
  };

  const filteredSessions = (history?.sessions || []).filter((sess) => {
    if (statusFilter === "all") return true;
    return sess.status === statusFilter;
  });

  const trendPoints = history?.score_trend || [];

  const renderTrendChart = () => {
    if (trendPoints.length < 2) return null;
    const width = 560;
    const height = 140;
    const padX = 28;
    const padY = 18;
    const innerW = width - padX * 2;
    const innerH = height - padY * 2;
    const toX = (idx: number) =>
      padX + (trendPoints.length === 1 ? innerW / 2 : (idx / (trendPoints.length - 1)) * innerW);
    const toY = (val: number) => padY + innerH - (Math.max(0, Math.min(100, val)) / 100) * innerH;

    const overallPath = trendPoints
      .map((pt, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(pt.overall_score).toFixed(1)}`)
      .join(" ");

    const commPoints = trendPoints
      .map((pt, i) => ({ x: toX(i), val: pt.communication_score }))
      .filter((p) => p.val !== null && p.val !== undefined) as Array<{ x: number; val: number }>;
    const commPath = commPoints
      .map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${toY(pt.val).toFixed(1)}`)
      .join(" ");

    return (
      <div className="bg-white border border-[#E5E9EF] rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[#202B38] flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-[#F5A623]" />
            Session Score Trend
          </h2>
          <div className="flex items-center gap-4 text-[11px] text-[#8993A0]">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-0.5 bg-[#123E63] inline-block rounded" />
              Overall Score
            </span>
            {commPoints.length >= 2 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-0.5 bg-[#F5A623] inline-block rounded" />
                Communication
              </span>
            )}
          </div>
        </div>
        <div className="w-full overflow-x-auto">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-36 min-w-[320px]"
            role="img"
            aria-label="Mock interview score trend across completed sessions"
          >
            {[0, 25, 50, 75, 100].map((tick) => (
              <g key={tick}>
                <line
                  x1={padX}
                  x2={width - padX}
                  y1={toY(tick)}
                  y2={toY(tick)}
                  stroke="#E5E9EF"
                  strokeDasharray="3 3"
                />
                <text x={4} y={toY(tick) + 3} fontSize="9" fill="#8993A0">
                  {tick}
                </text>
              </g>
            ))}
            <path d={overallPath} fill="none" stroke="#123E63" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            {commPoints.length >= 2 && (
              <path d={commPath} fill="none" stroke="#F5A623" strokeWidth="2" strokeDasharray="4 3" strokeLinecap="round" strokeLinejoin="round" />
            )}
            {trendPoints.map((pt, i) => (
              <g key={pt.session_id}>
                <circle cx={toX(i)} cy={toY(pt.overall_score)} r="4" fill="#123E63">
                  <title>{`${pt.label}: Overall ${Math.round(pt.overall_score)}/100`}</title>
                </circle>
                {pt.communication_score !== null && pt.communication_score !== undefined && (
                  <circle cx={toX(i)} cy={toY(pt.communication_score)} r="3" fill="#F5A623">
                    <title>{`${pt.label}: Communication ${Math.round(pt.communication_score)}/100`}</title>
                  </circle>
                )}
                <text x={toX(i)} y={height - 4} fontSize="9" fill="#8993A0" textAnchor="middle">
                  {pt.label}
                </text>
              </g>
            ))}
          </svg>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#123E63]/10 text-[#123E63] text-xs font-semibold mb-2">
            <History className="w-3.5 h-3.5 text-[#F5A623]" />
            Interview Journey & Tracking
          </div>
          <h1 className="text-2xl font-bold text-[#202B38] tracking-tight">
            Your Mock Interview History
          </h1>
          <p className="text-[#8993A0] text-xs mt-1">
            Review past mock interview performances, question evaluations, and track placement readiness over time.
          </p>
        </div>

        <Link
          href="/interview"
          className="flex items-center gap-2 px-5 py-2.5 bg-[#F5A623] hover:bg-[#E09612] text-white text-xs font-semibold rounded-xl transition shadow-sm self-start md:self-auto"
        >
          <RotateCcw className="w-4 h-4" />
          <span>New Mock Session</span>
        </Link>
      </div>

      {/* Error Banner */}
      {errorMsg && (
        <div
          role="alert"
          className="bg-rose-50 border border-rose-200 rounded-2xl p-4 flex items-center justify-between gap-3 text-xs text-rose-700"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={fetchHistory}
            className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded-lg font-semibold shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* Analytics Summary Banner */}
      {history && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-[#123E63] text-white rounded-2xl p-5 shadow-sm text-center space-y-1">
              <span className="text-[11px] uppercase font-semibold text-white/70">Total Interviews</span>
              <div className="text-3xl font-extrabold text-white">{history.total_interviews}</div>
              <p className="text-xs text-white/70">Practice sessions initiated</p>
            </div>

            <div className="bg-white border border-[#E5E9EF] rounded-2xl p-5 shadow-sm text-center space-y-1">
              <span className="text-[11px] uppercase font-semibold text-[#8993A0]">Completed Sessions</span>
              <div className="text-3xl font-extrabold text-emerald-600">{history.completed_interviews}</div>
              <p className="text-xs text-[#8993A0]">Fully evaluated mock tests</p>
            </div>

            <div className="bg-white border border-[#E5E9EF] rounded-2xl p-5 shadow-sm text-center space-y-1">
              <span className="text-[11px] uppercase font-semibold text-[#8993A0]">Average Performance</span>
              <div className="text-3xl font-extrabold text-[#F5A623]">
                {history.completed_interviews > 0 ? (
                  <>
                    {Math.round(history.average_score)}
                    <span className="text-base font-normal text-[#8993A0]">/100</span>
                  </>
                ) : (
                  <span className="text-xl text-[#8993A0]">N/A</span>
                )}
              </div>
              <p className="text-xs text-[#8993A0]">Across completed interviews</p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="bg-white border border-[#E5E9EF] rounded-xl px-4 py-3 flex items-center justify-between text-xs">
              <span className="text-[#8993A0] font-semibold">Technical Avg</span>
              <span className="font-bold text-[#123E63]">
                {history.average_technical_score !== null && history.average_technical_score !== undefined
                  ? `${Math.round(history.average_technical_score)}/100`
                  : "—"}
              </span>
            </div>
            <div className="bg-white border border-[#E5E9EF] rounded-xl px-4 py-3 flex items-center justify-between text-xs">
              <span className="text-[#8993A0] font-semibold">Communication Avg</span>
              <span className="font-bold text-[#F5A623]">
                {history.average_communication_score !== null && history.average_communication_score !== undefined
                  ? `${Math.round(history.average_communication_score)}/100`
                  : "—"}
              </span>
            </div>
            <div className="bg-white border border-[#E5E9EF] rounded-xl px-4 py-3 flex items-center justify-between text-xs">
              <span className="text-[#8993A0] font-semibold">Voice Fluency Avg</span>
              <span className="font-bold text-emerald-700">
                {history.average_voice_fluency_score !== null && history.average_voice_fluency_score !== undefined
                  ? `${Math.round(history.average_voice_fluency_score)}/100`
                  : "—"}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Score Trend Chart */}
      {renderTrendChart()}

      {/* History List */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="text-base font-bold text-[#202B38] flex items-center gap-2">
            <span>Previous Interview Attempts</span>
          </h2>

          <div className="flex items-center gap-1.5 bg-[#F1F3F6] p-1 rounded-xl self-start sm:self-auto">
            {[
              { label: "All", val: "all" as const },
              { label: "Completed", val: "completed" as const },
              { label: "In Progress", val: "in_progress" as const },
            ].map((pill) => (
              <button
                key={pill.val}
                type="button"
                onClick={() => setStatusFilter(pill.val)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition ${
                  statusFilter === pill.val
                    ? "bg-[#123E63] text-white shadow-xs"
                    : "text-[#8993A0] hover:text-[#202B38]"
                }`}
              >
                {pill.label}
              </button>
            ))}
          </div>
        </div>

        {history && filteredSessions.length > 0 ? (
          <div className="space-y-3">
            {filteredSessions.map((sess) => (
              <div
                key={sess.id}
                className="bg-white border border-[#E5E9EF] rounded-2xl p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:shadow-sm transition"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-bold text-[#202B38] text-sm">
                      {sess.target_role}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#123E63]/10 text-[#123E63] font-semibold">
                      {sess.interview_type.toUpperCase()}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#F1F3F6] text-[#8993A0] font-medium border border-[#E5E9EF]">
                      {sess.experience_level}
                    </span>
                  </div>

                  <div className="flex items-center gap-4 text-xs text-[#8993A0] flex-wrap">
                    <span className="flex items-center gap-1">
                      <Calendar className="w-3.5 h-3.5 text-[#8993A0]" />
                      {new Date(sess.started_at).toLocaleDateString()} {new Date(sess.started_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>
                    <span className="flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5 text-[#8993A0]" />
                      {sess.duration_minutes} mins ({sess.answered_count ?? 0}/{sess.total_questions} answered)
                    </span>
                    <span>
                      Status:{" "}
                      <strong className={sess.status === "completed" ? "text-emerald-600" : "text-amber-600"}>
                        {sess.status}
                      </strong>
                    </span>
                  </div>

                  {(sess.technical_score !== null && sess.technical_score !== undefined) ||
                  (sess.communication_score !== null && sess.communication_score !== undefined) ||
                  (sess.voice_fluency_score !== null && sess.voice_fluency_score !== undefined) ? (
                    <div className="flex items-center gap-2 flex-wrap pt-1 text-[10px] font-semibold">
                      {sess.technical_score !== null && sess.technical_score !== undefined && (
                        <span className="px-2 py-0.5 rounded-md bg-blue-50 text-[#123E63] border border-blue-100">
                          Tech: {Math.round(sess.technical_score)}
                        </span>
                      )}
                      {sess.communication_score !== null && sess.communication_score !== undefined && (
                        <span className="px-2 py-0.5 rounded-md bg-amber-50 text-amber-800 border border-amber-100">
                          Comm: {Math.round(sess.communication_score)}
                        </span>
                      )}
                      {sess.voice_fluency_score !== null && sess.voice_fluency_score !== undefined && (
                        <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-100">
                          Voice: {Math.round(sess.voice_fluency_score)}
                        </span>
                      )}
                    </div>
                  ) : null}
                </div>

                <div className="flex items-center gap-3">
                  {sess.overall_score !== null && sess.overall_score !== undefined ? (
                    <div className={`px-3 py-1.5 rounded-xl border text-xs font-bold text-center ${getScoreBadgeColor(sess.overall_score)}`}>
                      {Math.round(sess.overall_score)}<span className="text-[10px] font-normal opacity-80">/100</span>
                    </div>
                  ) : null}

                  {sess.status === "completed" ? (
                    <Link
                      href={`/interview/${sess.id}/results`}
                      className="flex items-center gap-1.5 px-4 py-2 bg-[#123E63] hover:bg-[#0D3557] text-white rounded-xl text-xs font-semibold transition shadow-sm"
                    >
                      <span>View Rubric</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  ) : (
                    <Link
                      href={`/interview/${sess.id}`}
                      className="flex items-center gap-1.5 px-4 py-2 bg-[#F5A623] hover:bg-[#E09612] text-white rounded-xl text-xs font-semibold transition shadow-sm"
                    >
                      <Play className="w-3.5 h-3.5 fill-current" />
                      <span>Resume</span>
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : history && history.sessions.length > 0 ? (
          <div className="bg-white border border-[#E5E9EF] rounded-2xl p-8 text-center text-xs text-[#8993A0]">
            No sessions match the selected filter ({statusFilter.replace("_", " ")}).
          </div>
        ) : (
          <div className="bg-white border border-[#E5E9EF] rounded-2xl p-12 text-center space-y-4">
            <div className="w-12 h-12 rounded-full bg-[#F1F3F6] border border-[#E5E9EF] flex items-center justify-center text-[#8993A0] mx-auto">
              <History className="w-6 h-6 text-[#123E63]" />
            </div>
            <h3 className="text-sm font-bold text-[#202B38]">No Mock Interviews Yet</h3>
            <p className="text-[#8993A0] text-xs max-w-sm mx-auto">
              You haven&apos;t practiced any mock interviews so far. Configure your first personalized interview to test your placement readiness.
            </p>
            <Link
              href="/interview"
              className="inline-flex items-center gap-2 px-5 py-2.5 bg-[#123E63] hover:bg-[#0D3557] text-white rounded-xl text-xs font-semibold transition shadow-sm"
            >
              <span>Start Your First Interview</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}