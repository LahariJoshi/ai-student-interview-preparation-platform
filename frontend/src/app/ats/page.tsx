"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/api";
import { getAnalysisModeMeta } from "@/lib/analysisMode";
import AnalysisProgressBanner from "@/components/shared/AnalysisProgressBanner";
import JobDescriptionForm from "@/components/ats/JobDescriptionForm";
import JobDescriptionList from "@/components/ats/JobDescriptionList";
import JobDescriptionSelector from "@/components/ats/JobDescriptionSelector";
import ResumeSelector from "@/components/ats/ResumeSelector";
import ATSResult from "@/components/ats/ATSResult";
import {
  ATSAnalysisHistoryItem,
  ATSAnalysisResult,
  JobDescription,
  JobDescriptionListResponse,
} from "@/types/ats";
import {
  Target,
  ArrowRight,
  Loader2,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  History,
} from "lucide-react";

export default function ATSPage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null);
  const [selectedJobDescriptionId, setSelectedJobDescriptionId] = useState<string | null>(null);
  const [availableJobDescriptions, setAvailableJobDescriptions] = useState<JobDescription[]>([]);
  const [isLoadingJds, setIsLoadingJds] = useState(true);
  const [jdsError, setJdsError] = useState<string | null>(null);
  const [atsResult, setAtsResult] = useState<ATSAnalysisResult | null>(null);
  const [atsHistory, setAtsHistory] = useState<ATSAnalysisHistoryItem[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisNotice, setAnalysisNotice] = useState<{
    tone: "hybrid" | "warning" | "neutral";
    message: string;
  } | null>(null);
  const inFlightRef = useRef(false);
  const mountedRef = useRef(true);
  const analyzeAbortRef = useRef<AbortController | null>(null);

  const loadJobDescriptions = useCallback(async (signal?: AbortSignal) => {
    setIsLoadingJds(true);
    setJdsError(null);
    try {
      const data = await apiFetch<JobDescriptionListResponse>(`/ats/job-descriptions?t=${Date.now()}`, {
        cache: "no-store",
        signal,
      });
      if (!mountedRef.current || signal?.aborted) return;
      setAvailableJobDescriptions(data.job_descriptions || []);
    } catch (err: any) {
      if (!mountedRef.current || err?.name === "AbortError") return;
      setJdsError(err instanceof Error ? err.message : "Failed to load job descriptions.");
      setAvailableJobDescriptions([]);
    } finally {
      if (mountedRef.current) {
        setIsLoadingJds(false);
      }
    }
  }, []);

  const loadPersistedATS = useCallback(async (signal?: AbortSignal) => {
    try {
      const [latest, history] = await Promise.all([
        apiFetch<ATSAnalysisResult | null>(`/ats/latest?t=${Date.now()}`, { cache: "no-store", signal }),
        apiFetch<ATSAnalysisHistoryItem[]>(`/ats/history?t=${Date.now()}`, { cache: "no-store", signal }),
      ]);
      if (!mountedRef.current || signal?.aborted) return;
      setAtsResult(latest || null);
      setAtsHistory(Array.isArray(history) ? history : []);
    } catch {
      // Preserve UI without blocking new runs if history fetch fails
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    const controller = new AbortController();
    if (!isLoading && user) {
      loadJobDescriptions(controller.signal);
      loadPersistedATS(controller.signal);
    }
    return () => {
      mountedRef.current = false;
      controller.abort();
    };
  }, [isLoading, user, loadJobDescriptions, loadPersistedATS]);

  useEffect(() => {
    return () => {
      analyzeAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const handleResumesUpdated = () => {
      if (user) {
        loadPersistedATS();
      }
    };
    window.addEventListener("resumes_updated", handleResumesUpdated);
    return () => {
      window.removeEventListener("resumes_updated", handleResumesUpdated);
    };
  }, [user, loadPersistedATS]);

  useEffect(() => {
    if (!isLoading && !user) {
      router.push("/login");
    }
  }, [user, isLoading, router]);

  if (isLoading) {
    return (
      <div className="py-20 text-center text-[#8993A0]">
        <div className="animate-spin w-8 h-8 border-2 border-[#123E63] border-t-transparent rounded-full mx-auto mb-4" />
        <p className="text-xs font-semibold">Loading ATS Engine...</p>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  const handleJobDescriptionCreated = (jobDescription: JobDescription) => {
    setAvailableJobDescriptions((prev) => [
      jobDescription,
      ...prev.filter((j) => j.id !== jobDescription.id),
    ]);
    setSelectedJobDescriptionId(jobDescription.id);
  };

  const canAnalyze = Boolean(selectedResumeId && selectedJobDescriptionId);

  const handleAnalyzeATS = async () => {
    if (!selectedResumeId || !selectedJobDescriptionId) {
      setAnalysisError("Please select a text-extracted resume and a target job description first.");
      return;
    }
    if (inFlightRef.current || isAnalyzing) {
      return;
    }

    const controller = new AbortController();
    analyzeAbortRef.current = controller;

    try {
      inFlightRef.current = true;
      setIsAnalyzing(true);
      setAnalysisError(null);
      setAnalysisNotice(null);

      const result = await apiFetch<ATSAnalysisResult>("/ats/analyze", {
        method: "POST",
        signal: controller.signal,
        body: JSON.stringify({
          resume_id: selectedResumeId,
          job_description_id: selectedJobDescriptionId,
          ...(selectedModel ? { model: selectedModel } : {}),
        }),
      });
      if (!mountedRef.current || controller.signal.aborted) {
        return;
      }

      setAtsResult(result);

      const historyItem: ATSAnalysisHistoryItem = {
        analysis_id: result.analysis_id,
        resume_id: result.resume_id,
        job_description_id: result.job_description_id,
        analysis_status: result.analysis_status,
        keyword_match_mode: result.keyword_match_mode,
        has_recognized_jd_skills: result.has_recognized_jd_skills,
        ats_score: result.ats_score,
        formatting_score: result.formatting_score,
        keyword_match_score: result.keyword_match_score,
        semantic_similarity_score: result.semantic_similarity_score,
        action_impact_score: result.action_impact_score,
        analyzed_at: result.analyzed_at,
        scoring_version: result.scoring_version,
        analysis_mode: result.analysis_mode,
        model_used: result.model_used,
      };
      setAtsHistory((prev) =>
        [historyItem, ...prev.filter((item) => item.analysis_id !== result.analysis_id)].slice(0, 20)
      );

      if (result.keyword_match_mode === "insufficient_jd_signal" || result.ats_score === null) {
        setAnalysisNotice({
          tone: "warning",
          message:
            result.insufficient_jd_reason ||
            "Job description lacks enough skill requirements to compute a full ATS score.",
        });
      } else {
        const modeMeta = getAnalysisModeMeta({
          analysisMode: result.analysis_mode,
          modelUsed: result.model_used,
          fallbackReason: result.fallback_reason,
          scoringVersion: result.scoring_version,
          isAts: true,
        });
        if (modeMeta.tone === "hybrid") {
          setAnalysisNotice({
            tone: "hybrid",
            message:
              "Hybrid AI ATS analysis completed using deterministic matching and validated Ollama alignment.",
          });
        } else {
          setAnalysisNotice({
            tone: modeMeta.tone,
            message:
              modeMeta.fallbackNotice ||
              "ATS match computed using objective deterministic rules only (contextual AI unavailable).",
          });
        }
      }
    } catch (error: any) {
      if (!mountedRef.current || error?.name === "AbortError") {
        return;
      }
      setAnalysisError(
        error instanceof Error ? error.message : "Failed to analyze resume."
      );
    } finally {
      if (analyzeAbortRef.current === controller) {
        analyzeAbortRef.current = null;
      }
      inFlightRef.current = false;
      if (mountedRef.current) {
        setIsAnalyzing(false);
      }
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Header */}
      <div className="bg-white rounded-2xl p-6 sm:p-7 shadow-card border border-[#E5E9EF] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#123E63]/10 border border-[#123E63]/20 text-[#123E63] text-xs font-semibold mb-2">
            <Target className="w-3.5 h-3.5 text-[#F5A623]" />
            Multi-Dimensional Matcher
          </div>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[#202B38] tracking-tight">
            ATS Resume Matcher
          </h2>
          <p className="text-xs sm:text-sm text-[#8993A0] mt-1">
            Compare your resume against real target job descriptions using keyword frequency and semantic sentence embeddings.
          </p>
        </div>

        <Link
          href="/resume"
          className="px-4 py-2.5 rounded-xl bg-[#F8F9FA] hover:bg-[#EAEFF5] text-[#123E63] border border-[#E5E9EF] text-xs font-bold transition flex items-center gap-1.5 self-start sm:self-auto"
        >
          <span>Manage Resumes</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {/* Job Description Management */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <JobDescriptionForm onCreated={handleJobDescriptionCreated} />
        <JobDescriptionList
          refreshKey={0}
          externalJobDescriptions={availableJobDescriptions}
          externalLoading={isLoadingJds}
          externalError={jdsError}
          onDeleted={(jobDescriptionId) => {
            setAvailableJobDescriptions((prev) =>
              prev.filter((job) => job.id !== jobDescriptionId)
            );
            if (selectedJobDescriptionId === jobDescriptionId) {
              setSelectedJobDescriptionId(null);
            }
            loadPersistedATS();
          }}
        />
      </div>

      {/* Selectors */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ResumeSelector
          selectedResumeId={selectedResumeId}
          onSelect={setSelectedResumeId}
        />
        <JobDescriptionSelector
          selectedJobDescriptionId={selectedJobDescriptionId}
          onSelect={setSelectedJobDescriptionId}
          externalJobDescriptions={availableJobDescriptions}
          externalLoading={isLoadingJds}
          externalError={jdsError}
        />
      </div>

      {/* Analyze Action Trigger */}
      <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <span className="text-xs font-semibold text-[#8993A0]">
            Select a verified resume and target job description, then run Hybrid AI ATS analysis.
          </span>
          <div className="flex items-center gap-2 text-xs shrink-0">
            <label htmlFor="ats-model-select" className="text-[#8993A0] font-semibold">
              Local AI Model:
            </label>
            <select
              id="ats-model-select"
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="px-2.5 py-1 rounded-lg border border-[#E5E9EF] bg-[#F8F9FA] text-[#202B38] font-semibold text-xs"
            >
              <option value="">Auto (gemma3:4b / qwen3:4b)</option>
              <option value="gemma3:4b">gemma3:4b</option>
              <option value="qwen3:4b">qwen3:4b</option>
            </select>
          </div>
        </div>

        <button
          type="button"
          onClick={handleAnalyzeATS}
          disabled={!canAnalyze || isAnalyzing}
          className="w-full py-3.5 rounded-xl bg-[#123E63] hover:bg-[#0D3557] disabled:bg-[#F1F3F6] disabled:text-[#8993A0] disabled:cursor-not-allowed text-white font-bold transition text-xs shadow-md flex items-center justify-center gap-2"
        >
          {isAnalyzing ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin text-[#F5A623]" />
              <span>Running Hybrid Semantic &amp; Keyword ATS Pipeline...</span>
            </>
          ) : canAnalyze ? (
            <>
              <Sparkles className="w-4 h-4 text-[#F5A623]" />
              <span>Run Complete ATS Match Analysis</span>
            </>
          ) : (
            <span>Select a verified, text-extracted Resume and a Job Description above</span>
          )}
        </button>

        <AnalysisProgressBanner active={isAnalyzing} mode="ats" />

        {canAnalyze && !isAnalyzing && !analysisNotice && (
          <div className="mt-3 text-center text-xs text-emerald-600 font-semibold flex items-center justify-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            <span>Target resume and job description selected and ready for analysis</span>
          </div>
        )}

        {analysisNotice && !isAnalyzing && (
          <div
            className={`mt-3 p-3 rounded-xl border text-xs flex items-start gap-2 ${
              analysisNotice.tone === "hybrid"
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : analysisNotice.tone === "warning"
                  ? "bg-amber-50 border-amber-300 text-amber-900"
                  : "bg-[#F8F9FA] border-[#E5E9EF] text-[#202B38]"
            }`}
          >
            {analysisNotice.tone === "hybrid" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-[#F5A623] shrink-0 mt-0.5" />
            )}
            <span>{analysisNotice.message}</span>
          </div>
        )}

        {analysisError && (
          <div className="mt-3 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center justify-center gap-2">
            <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
            <span>{analysisError}</span>
          </div>
        )}
      </div>

      {/* ATS Result Display */}
      {atsResult && (
        <div className="bg-white rounded-2xl p-6 sm:p-7 shadow-card border border-[#E5E9EF]">
          <ATSResult result={atsResult} />
        </div>
      )}

      {/* Recent ATS History */}
      {atsHistory.length > 0 && (
        <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-4">
          <div className="flex items-center justify-between border-b border-[#E5E9EF] pb-3">
            <div className="flex items-center gap-2">
              <History className="w-4 h-4 text-[#123E63]" />
              <h3 className="text-base font-bold text-[#202B38]">Recent ATS Analyses</h3>
            </div>
            <span className="text-xs text-[#8993A0]">{atsHistory.length} saved</span>
          </div>

          <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
            {atsHistory.map((item) => {
              const matchedJd = availableJobDescriptions.find(
                (j) => j.id === item.job_description_id
              );
              const dateLabel = item.analyzed_at
                ? new Date(item.analyzed_at).toLocaleString()
                : "Recent";

              const isInsufficient =
                item.keyword_match_mode === "insufficient_jd_signal" ||
                item.analysis_status === "insufficient_jd_signal" ||
                item.ats_score === null;

              return (
                <div
                  key={item.analysis_id}
                  className="p-3 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-bold text-[#202B38] truncate">
                      {matchedJd ? matchedJd.title : "Target Job Description"}
                    </p>
                    <p className="text-[11px] text-[#8993A0]">{dateLabel}</p>
                  </div>
                  {isInsufficient ? (
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="text-[11px] font-medium text-amber-800">
                        Insufficient JD Information
                      </span>
                      <span className="px-2.5 py-1 rounded-full bg-amber-100 border border-amber-300 text-amber-900 font-bold text-[11px]">
                        Unavailable
                      </span>
                    </div>
                  ) : (
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="text-[11px] text-[#8993A0]">
                        Keyword {Math.round(item.keyword_match_score || 0)}% · Semantic{" "}
                        {Math.round(item.semantic_similarity_score || 0)}%
                      </span>
                      <span className="px-2.5 py-1 rounded-full bg-[#123E63] text-white font-bold text-[11px]">
                        {Math.round(item.ats_score || 0)}/100
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
