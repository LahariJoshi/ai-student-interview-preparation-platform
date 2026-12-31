"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/api";
import {
  Sparkles,
  Award,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  TrendingUp,
  Volume2,
  BookOpen,
  Code2,
  FileText,
  RotateCcw,
  History,
  HelpCircle,
  Briefcase,
  Target,
  Cpu,
  Info,
  Clock,
} from "lucide-react";
import { InterviewResultsResponse } from "@/types/interview";

export default function InterviewResultsPage() {
  const params = useParams();
  const router = useRouter();
  const sessionId = params.sessionId as string;
  const { user, isLoading: authLoading } = useAuth();

  const [results, setResults] = useState<InterviewResultsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchResults = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await apiFetch<InterviewResultsResponse>(`/interviews/sessions/${sessionId}/results`);
      setResults(data);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to load interview results.");
    } finally {
      setIsLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.push("/login");
      return;
    }

    if (sessionId) {
      fetchResults();
    }
  }, [sessionId, user, authLoading, fetchResults, router]);

  if (authLoading || isLoading) {
    return (
      <div className="py-24 text-center text-[#8993A0]">
        <div className="w-8 h-8 border-3 border-[#123E63] border-t-transparent rounded-full animate-spin mx-auto mb-3" />
        <p className="text-sm font-medium">Compiling evaluation analytics & transparent rubric...</p>
      </div>
    );
  }

  if (errorMsg || !results) {
    return (
      <div className="max-w-xl mx-auto py-16 text-center space-y-4">
        <div className="w-14 h-14 rounded-full bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-500 mx-auto">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <h2 className="text-xl font-bold text-[#202B38]">Results Unavailable</h2>
        <p className="text-[#8993A0] text-sm">{errorMsg || "Could not retrieve results."}</p>
        <Link
          href="/interview"
          className="inline-block px-6 py-2.5 bg-[#123E63] hover:bg-[#0D3557] text-white rounded-xl text-sm font-semibold transition shadow-sm"
        >
          Return to Studio
        </Link>
      </div>
    );
  }

  const getScoreBadgeColor = (score: number) => {
    if (score >= 80) return "text-emerald-700 border-emerald-200 bg-emerald-50";
    if (score >= 60) return "text-[#123E63] border-blue-200 bg-blue-50";
    return "text-amber-700 border-amber-200 bg-amber-50";
  };

  const formatDurationUsed = (seconds?: number | null) => {
    if (seconds === null || seconds === undefined || seconds <= 0) return null;
    const total = Math.round(seconds);
    const mins = Math.floor(total / 60);
    const secs = total % 60;
    return mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
  };

  const durationLabel = formatDurationUsed(results.duration_seconds_used);
  const answeredCount = results.answered_count ?? results.answers.length;

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2 flex-wrap">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#123E63]/10 text-[#123E63] text-xs font-semibold">
              <Award className="w-3.5 h-3.5 text-[#F5A623]" />
              Interview Performance Report
            </div>
            {results.evaluation_source === "ollama" && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-semibold">
                <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                AI-Evaluated (Ollama)
              </span>
            )}
            {results.evaluation_source === "offline_fallback" && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-xs font-semibold">
                <Cpu className="w-3.5 h-3.5 text-amber-600" />
                Offline Standard Evaluator
              </span>
            )}
            {results.evaluation_source === "hybrid" && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-blue-50 text-[#123E63] border border-blue-200 text-xs font-semibold">
                <Sparkles className="w-3.5 h-3.5 text-[#F5A623]" />
                Hybrid AI & Heuristic Evaluation
              </span>
            )}
            {(!results.evaluation_source || results.evaluation_source === "standard") && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200 text-xs font-semibold">
                <Award className="w-3.5 h-3.5 text-slate-500" />
                Standard Rubric Evaluation
              </span>
            )}
            {results.auto_ended && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold">
                <Clock className="w-3.5 h-3.5 text-rose-500" />
                Auto-Ended (Time Expired)
              </span>
            )}
          </div>
          <h1 className="text-2xl font-bold text-[#202B38] tracking-tight">
            Session Evaluation & Feedback
          </h1>
          <p className="text-[#8993A0] text-xs mt-1">
            Target Role: <span className="text-[#202B38] font-semibold">{results.target_role}</span> • Level: {results.experience_level} • {new Date(results.started_at).toLocaleDateString()} • {answeredCount}/{results.total_questions} answered{durationLabel ? ` • Duration: ${durationLabel}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Link
            href="/interview"
            className="flex items-center gap-2 px-4 py-2 bg-[#F5A623] hover:bg-[#E09612] text-white text-xs font-semibold rounded-xl transition shadow-sm"
          >
            <RotateCcw className="w-4 h-4" />
            <span>Practice Another</span>
          </Link>
          <Link
            href="/interview/history"
            className="flex items-center gap-2 px-4 py-2 bg-white hover:bg-slate-50 border border-[#E5E9EF] text-[#202B38] text-xs font-semibold rounded-xl transition shadow-sm"
          >
            <History className="w-4 h-4 text-[#123E63]" />
            <span>History</span>
          </Link>
        </div>
      </div>

      {/* Explanatory Fallback & Multi-Source Notice */}
      {results.evaluation_source === "offline_fallback" && (
        <div
          role="status"
          aria-live="polite"
          className="bg-amber-50/90 border border-amber-200 rounded-2xl p-4 flex items-start gap-3 text-xs text-amber-800"
        >
          <Info className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <p className="font-bold text-amber-900">Offline Evaluation Active</p>
            <p className="text-amber-700 leading-relaxed text-[11px]">
              Your responses were evaluated using our offline semantic matching and multi-criteria rubric. All your answers, scores, and feedback were fully preserved and scored according to industry standards.
            </p>
          </div>
        </div>
      )}
      {results.evaluation_source === "hybrid" && (
        <div
          role="status"
          aria-live="polite"
          className="bg-blue-50/90 border border-blue-200 rounded-2xl p-4 flex items-start gap-3 text-xs text-[#123E63]"
        >
          <Info className="w-4 h-4 text-[#123E63] shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <p className="font-bold text-[#123E63]">Multi-Source Evaluation</p>
            <p className="text-[#123E63]/80 leading-relaxed text-[11px]">
              This session utilized a combination of Ollama local AI inference and our offline semantic evaluator to ensure seamless, uninterrupted question evaluation.
            </p>
          </div>
        </div>
      )}

      {/* Primary Score Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Overall Score - Solid Navy Card */}
        <div className="bg-[#123E63] text-white rounded-2xl p-6 shadow-sm flex flex-col items-center justify-center text-center space-y-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-white/70">
            Overall Readiness Score
          </span>
          <div className="text-4xl font-extrabold text-white">
            {Math.round(results.overall_score)}<span className="text-lg font-normal text-white/70">/100</span>
          </div>
          <p className="text-xs text-white/70">Automated student practice evaluation</p>
        </div>

        {/* Technical Accuracy - White Card */}
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm flex flex-col items-center justify-center text-center space-y-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8993A0]">
            Technical Proficiency
          </span>
          <div className="text-3xl font-extrabold text-[#123E63]">
            {results.technical_score !== null && results.technical_score !== undefined ? (
              <>
                {Math.round(results.technical_score)}<span className="text-lg font-normal text-[#8993A0]">/100</span>
              </>
            ) : (
              <span className="text-base font-semibold text-[#8993A0]">N/A (Behavioral Track)</span>
            )}
          </div>
          <p className="text-xs text-[#8993A0]">
            {results.technical_score !== null && results.technical_score !== undefined
              ? "Concept coverage & architecture depth"
              : "Evaluated on interpersonal & behavioral competencies"}
          </p>
        </div>

        {/* Communication & Delivery - White Card */}
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm flex flex-col items-center justify-center text-center space-y-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8993A0]">
            Clarity & Communication
          </span>
          <div className="text-3xl font-extrabold text-[#F5A623]">
            {Math.round(results.communication_score)}<span className="text-lg font-normal text-[#8993A0]">/100</span>
          </div>
          <p className="text-xs text-[#8993A0]">Structure, articulation & pacing</p>
        </div>
      </div>

      {/* Auto-Ended Notice */}
      {results.auto_ended && (
        <div
          role="status"
          aria-live="polite"
          className="bg-rose-50/80 border border-rose-200 rounded-2xl p-4 flex items-start gap-3 text-xs text-rose-800"
        >
          <Clock className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <p className="font-bold text-rose-900">Session Automatically Completed When Time Expired</p>
            <p className="text-rose-700 leading-relaxed text-[11px]">
              Your interview timer reached 0:00. All submitted responses (including any active draft answer saved at expiry) were evaluated and stored here.
            </p>
          </div>
        </div>
      )}

      {/* Session-Wide Voice Delivery Summary (only when real voice answers exist) */}
      {results.voice_summary && results.voice_summary.voice_answer_count > 0 && (
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-sm font-bold text-[#202B38] flex items-center gap-2">
              <Volume2 className="w-4 h-4 text-[#F5A623]" />
              Voice Delivery Analysis ({results.voice_summary.voice_answer_count} voice {results.voice_summary.voice_answer_count === 1 ? "answer" : "answers"})
            </h3>
            {results.voice_summary.avg_stt_confidence !== null && results.voice_summary.avg_stt_confidence !== undefined && (
              <span className="text-[11px] font-medium text-[#8993A0]">
                STT Confidence: <strong className="text-[#202B38]">{Math.round(results.voice_summary.avg_stt_confidence * 100)}%</strong>
              </span>
            )}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="bg-[#F8FAFC] border border-[#E5E9EF] rounded-xl p-3">
              <span className="text-[10px] uppercase font-semibold text-[#8993A0] block">Avg Speaking Speed</span>
              <span className="text-lg font-extrabold text-[#123E63]">{results.voice_summary.avg_speaking_rate_wpm} <span className="text-xs font-normal text-[#8993A0]">WPM</span></span>
            </div>
            <div className="bg-[#F8FAFC] border border-[#E5E9EF] rounded-xl p-3">
              <span className="text-[10px] uppercase font-semibold text-[#8993A0] block">Filler Words</span>
              <span className="text-lg font-extrabold text-[#202B38]">{results.voice_summary.total_filler_count} <span className="text-xs font-normal text-[#8993A0]">({results.voice_summary.avg_filler_rate_per_min}/min)</span></span>
            </div>
            <div className="bg-[#F8FAFC] border border-[#E5E9EF] rounded-xl p-3">
              <span className="text-[10px] uppercase font-semibold text-[#8993A0] block">Pauses</span>
              <span className="text-lg font-extrabold text-[#202B38]">{results.voice_summary.total_pause_count} <span className="text-xs font-normal text-[#8993A0]">(avg {results.voice_summary.avg_pause_seconds}s)</span></span>
              {results.voice_summary.total_long_pause_count > 0 && (
                <span className="text-[10px] text-amber-700 block">{results.voice_summary.total_long_pause_count} long pause(s)</span>
              )}
            </div>
            <div className="bg-[#F8FAFC] border border-[#E5E9EF] rounded-xl p-3">
              <span className="text-[10px] uppercase font-semibold text-[#8993A0] block">Voice Fluency Score</span>
              <span className="text-lg font-extrabold text-emerald-700">
                {results.voice_summary.voice_fluency_score !== null && results.voice_summary.voice_fluency_score !== undefined
                  ? `${Math.round(results.voice_summary.voice_fluency_score)}/100`
                  : "N/A"}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Strengths & Weaknesses Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Strengths */}
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-[#202B38] flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            Demonstrated Strengths
          </h3>
          <ul className="space-y-2 text-xs text-[#202B38]">
            {results.strengths.map((str, idx) => (
              <li key={idx} className="flex items-start gap-2 bg-emerald-50/60 border border-emerald-100 p-3 rounded-xl">
                <span className="text-emerald-600 font-bold">•</span>
                <span>{str}</span>
              </li>
            ))}
          </ul>
        </div>

        {/* Weaknesses / Growth Areas */}
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-[#202B38] flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-[#F5A623]" />
            Key Areas for Improvement
          </h3>
          <ul className="space-y-2 text-xs text-[#202B38]">
            {results.weaknesses.map((w, idx) => (
              <li key={idx} className="flex items-start gap-2 bg-amber-50/60 border border-amber-100 p-3 rounded-xl">
                <span className="text-[#F5A623] font-bold">•</span>
                <span>{w}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Actionable Learning Recommendations */}
      {results.recommendations && results.recommendations.length > 0 && (
        <div className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm space-y-4">
          <h3 className="text-sm font-bold text-[#202B38] flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#F5A623]" />
            Personalized Next Steps & Practice Recommendations
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {results.recommendations.map((rec, i) => (
              <div key={i} className="bg-[#F8FAFC] border border-[#E5E9EF] p-4 rounded-xl flex flex-col justify-between space-y-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    {rec.action_type === "coding" && <Code2 className="w-4 h-4 text-emerald-600" />}
                    {rec.action_type === "resume" && <FileText className="w-4 h-4 text-[#123E63]" />}
                    {rec.action_type === "study" && <BookOpen className="w-4 h-4 text-[#F5A623]" />}
                    <h4 className="text-xs font-bold text-[#202B38]">{rec.title}</h4>
                  </div>
                  <p className="text-[11px] text-[#8993A0] leading-relaxed">{rec.description}</p>
                </div>

                <Link
                  href={rec.link}
                  className="text-xs text-[#123E63] hover:text-[#0D3557] font-semibold inline-flex items-center gap-1 mt-auto pt-2"
                >
                  <span>Practice Now</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Detailed Question by Question Rubric Breakdown */}
      <div className="space-y-4">
        <h2 className="text-base font-bold text-[#202B38] flex items-center gap-2">
          <HelpCircle className="w-4 h-4 text-[#123E63]" />
          Question Breakdown & Transparent Rubrics
        </h2>

        {results.questions.map((q, idx) => {
          const matchingAnswer = results.answers.find((a) => a.question_id === q.id);

          return (
            <div key={q.id} className="bg-white border border-[#E5E9EF] rounded-2xl p-6 shadow-sm space-y-4">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 border-b border-[#E5E9EF] pb-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="w-6 h-6 rounded-lg bg-[#123E63] text-white font-bold text-xs flex items-center justify-center">
                    {idx + 1}
                  </span>
                  <span className="text-[11px] font-semibold text-[#8993A0] uppercase">
                    {q.category.replace("_", " ")} {q.topic_or_skill ? `• ${q.topic_or_skill}` : ""}
                  </span>
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold bg-[#F1F3F6] text-[#123E63]">
                    {q.difficulty}
                  </span>
                  {q.is_follow_up && (
                    <span
                      title={q.adaptive_reason || "Adaptive follow-up question"}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200"
                    >
                      <Sparkles className="w-3 h-3 text-[#F5A623]" />
                      Follow-up
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  {matchingAnswer?.evaluation_source === "ollama" && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                      Ollama AI
                    </span>
                  )}
                  {matchingAnswer?.evaluation_source === "offline_fallback" && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                      Offline Evaluator
                    </span>
                  )}
                  {matchingAnswer && (!matchingAnswer.evaluation_source || matchingAnswer.evaluation_source === "standard") && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 text-slate-600 border border-slate-200">
                      Standard Rubric
                    </span>
                  )}
                  {matchingAnswer && matchingAnswer.score !== null && matchingAnswer.score !== undefined && (
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getScoreBadgeColor(matchingAnswer.score)}`}>
                      Score: {Math.round(matchingAnswer.score)}/100
                    </span>
                  )}
                </div>
              </div>

              {/* Question text */}
              <p className="text-sm font-semibold text-[#202B38]">{q.question_text}</p>

              {/* Student Answer */}
              {matchingAnswer ? (
                <div className="space-y-3 bg-[#F8FAFC] p-4 rounded-xl border border-[#E5E9EF] text-xs">
                  <div className="flex items-center justify-between text-xs text-[#8993A0]">
                    <span className="font-semibold text-[#202B38]">Your Response:</span>
                    {matchingAnswer.is_voice_response && (
                      <span className="flex items-center gap-1 text-[#123E63] font-medium">
                        <Volume2 className="w-3.5 h-3.5 text-[#F5A623]" />
                        Voice Transcribed
                      </span>
                    )}
                  </div>
                  <p className="text-[#202B38] leading-relaxed italic bg-white p-3 rounded-lg border border-[#E5E9EF]">
                    &ldquo;{matchingAnswer.answer_text}&rdquo;
                  </p>

                  {/* Delivery metrics if voice */}
                  {matchingAnswer.is_voice_response && matchingAnswer.delivery_metrics && (
                    <div className="pt-2 border-t border-[#E5E9EF] space-y-2 text-xs">
                      <div className="flex flex-wrap gap-3 text-[#8993A0]">
                        {matchingAnswer.delivery_metrics.speaking_rate_wpm ? (
                          <span>
                            Pace: <strong className="text-[#202B38]">{matchingAnswer.delivery_metrics.speaking_rate_wpm} WPM</strong>
                          </span>
                        ) : null}
                        <span>
                          Fillers: <strong className="text-[#202B38]">{matchingAnswer.delivery_metrics.filler_count ?? 0}</strong>
                          {matchingAnswer.delivery_metrics.filler_rate_per_min !== undefined
                            ? ` (${matchingAnswer.delivery_metrics.filler_rate_per_min}/min)`
                            : ""}
                        </span>
                        {matchingAnswer.delivery_metrics.pause_count !== undefined && (
                          <span>
                            Pauses: <strong className="text-[#202B38]">{matchingAnswer.delivery_metrics.pause_count}</strong>
                            {matchingAnswer.delivery_metrics.total_pause_seconds
                              ? ` (${matchingAnswer.delivery_metrics.total_pause_seconds}s total)`
                              : ""}
                          </span>
                        )}
                        {matchingAnswer.delivery_metrics.fluency_score !== null &&
                          matchingAnswer.delivery_metrics.fluency_score !== undefined && (
                            <span className="text-emerald-700 font-semibold">
                              Fluency: {Math.round(matchingAnswer.delivery_metrics.fluency_score)}/100
                            </span>
                          )}
                      </div>
                      {matchingAnswer.delivery_metrics.filler_words && matchingAnswer.delivery_metrics.filler_words.length > 0 && (
                        <p className="text-[11px] text-[#8993A0]">
                          Detected fillers: <span className="text-[#202B38] font-medium">{matchingAnswer.delivery_metrics.filler_words.join(", ")}</span>
                        </p>
                      )}
                      {(matchingAnswer.delivery_metrics.fluency_verdict || matchingAnswer.delivery_metrics.pacing_verdict) && (
                        <p className="italic text-[11px] text-[#8993A0]">
                          {matchingAnswer.delivery_metrics.fluency_verdict || matchingAnswer.delivery_metrics.pacing_verdict}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Per-Question 4-Criterion Rubric Scores */}
                  {(matchingAnswer.relevance_score !== null ||
                    matchingAnswer.technical_accuracy_score !== null ||
                    matchingAnswer.completeness_score !== null ||
                    matchingAnswer.clarity_score !== null) && (
                    <div className="pt-2 border-t border-[#E5E9EF] space-y-2.5">
                      <span className="font-semibold text-[#123E63] text-xs block">Rubric Criteria Scores</span>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                        {[
                          { label: "Relevance", val: matchingAnswer.relevance_score },
                          {
                            label: "Technical Accuracy",
                            val: matchingAnswer.technical_accuracy_score,
                            naLabel: "N/A",
                          },
                          { label: "Completeness", val: matchingAnswer.completeness_score },
                          { label: "Clarity", val: matchingAnswer.clarity_score },
                        ].map((crit) => (
                          <div key={crit.label} className="bg-white border border-[#E5E9EF] rounded-lg p-2.5 space-y-1">
                            <div className="flex items-center justify-between text-[10px]">
                              <span className="text-[#8993A0] font-semibold truncate">{crit.label}</span>
                              <span className="font-bold text-[#202B38]">
                                {crit.val !== null && crit.val !== undefined
                                  ? `${Math.round(crit.val)}`
                                  : crit.naLabel || "—"}
                              </span>
                            </div>
                            <div className="h-1.5 w-full bg-[#F1F3F6] rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${
                                  (crit.val ?? 0) >= 80
                                    ? "bg-emerald-500"
                                    : (crit.val ?? 0) >= 60
                                    ? "bg-[#123E63]"
                                    : "bg-[#F5A623]"
                                }`}
                                style={{
                                  width:
                                    crit.val !== null && crit.val !== undefined
                                      ? `${Math.max(0, Math.min(100, crit.val))}%`
                                      : "0%",
                                }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>

                      {matchingAnswer.scoring_breakdown && matchingAnswer.scoring_breakdown.length > 0 && (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left border-collapse text-[11px] bg-white border border-[#E5E9EF] rounded-lg overflow-hidden">
                            <thead>
                              <tr className="bg-[#F1F3F6] text-[#8993A0] font-semibold uppercase text-[10px]">
                                <th className="py-1.5 px-2.5">Criterion</th>
                                <th className="py-1.5 px-2.5">Weight</th>
                                <th className="py-1.5 px-2.5">Score</th>
                                <th className="py-1.5 px-2.5">Pts</th>
                                <th className="py-1.5 px-2.5">Rating</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#E5E9EF]">
                              {matchingAnswer.scoring_breakdown.map((row, ri) => (
                                <tr key={ri} title={row.explanation}>
                                  <td className="py-1.5 px-2.5 font-medium text-[#202B38]">{row.criterion}</td>
                                  <td className="py-1.5 px-2.5 text-[#8993A0]">{Math.round(row.weight * 100)}%</td>
                                  <td className="py-1.5 px-2.5 font-semibold text-[#202B38]">{Math.round(row.score)}</td>
                                  <td className="py-1.5 px-2.5 text-[#123E63] font-semibold">{row.weighted_points.toFixed(1)}</td>
                                  <td className="py-1.5 px-2.5">
                                    <span className="text-[10px] font-semibold text-[#8993A0]">{row.band}</span>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Feedback and suggestions */}
                  {matchingAnswer.detailed_feedback && (
                    <div className="pt-2 border-t border-[#E5E9EF] space-y-1 text-xs">
                      <span className="font-semibold text-[#123E63]">Evaluation Feedback:</span>
                      <p className="text-[#202B38] leading-relaxed">{matchingAnswer.detailed_feedback}</p>
                    </div>
                  )}

                  {/* Concepts to revise */}
                  {matchingAnswer.concepts_to_revise && matchingAnswer.concepts_to_revise.length > 0 && (
                    <div className="space-y-1.5 text-xs pt-1">
                      <span className="font-semibold text-[#123E63]">Concepts to Revise:</span>
                      <div className="flex flex-wrap gap-1.5">
                        {matchingAnswer.concepts_to_revise.map((concept, ci) => (
                          <span
                            key={ci}
                            className="px-2.5 py-0.5 rounded-full bg-white border border-[#E5E9EF] text-[#123E63] text-[11px] font-medium"
                          >
                            {concept}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Improvement tips */}
                  {matchingAnswer.improvement_tips && matchingAnswer.improvement_tips.length > 0 && (
                    <div className="space-y-1 text-xs pt-1">
                      <span className="font-semibold text-[#F5A623]">Suggestions to Elevate:</span>
                      <ul className="list-disc list-inside text-[#202B38] space-y-0.5">
                        {matchingAnswer.improvement_tips.map((tip, ti) => (
                          <li key={ti}>{tip}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-xs text-[#8993A0] italic">No answer submitted for this question.</div>
              )}

              {/* Reference Answer */}
              {q.reference_answer && (
                <div className="bg-[#123E63]/5 p-4 rounded-xl border border-[#123E63]/15 text-xs space-y-1.5">
                  <span className="font-semibold text-[#123E63] flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5 text-[#F5A623]" />
                    Reference Answer / Ideal Strategy:
                  </span>
                  <p className="text-[#202B38] leading-relaxed">{q.reference_answer}</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}