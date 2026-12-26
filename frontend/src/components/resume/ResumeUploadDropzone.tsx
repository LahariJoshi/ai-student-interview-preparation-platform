"use client";

import React, { useState, useEffect, useRef } from "react";
import { apiFetch, getApiBaseUrl } from "@/lib/api";
import {
  UploadCloud,
  FileText,
  Trash2,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Loader2,
  Sparkles,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
} from "lucide-react";
import ResumeAnalysis from "./ResumeAnalysis";
import AnalysisProgressBanner from "@/components/shared/AnalysisProgressBanner";
import { getAnalysisModeMeta } from "@/lib/analysisMode";
import { ResumeAnalysisData, ResumeItem } from "@/types/resume";

export type { ResumeItem };

export default function ResumeUploadDropzone() {
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string | null>(null);
  const [selectedAnalysisData, setSelectedAnalysisData] = useState<ResumeAnalysisData | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [analysisRefreshKey, setAnalysisRefreshKey] = useState<number>(0);
  const [isUploading, setIsUploading] = useState(false);
  const [extractingId, setExtractingId] = useState<string | null>(null);
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);
  const [analyzedIds, setAnalyzedIds] = useState<Set<string>>(new Set());
  const [isLoadingList, setIsLoadingList] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [warningNotice, setWarningNotice] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const inFlightAnalyzeRef = useRef<Set<string>>(new Set());
  const inFlightExtractRef = useRef<Set<string>>(new Set());
  const analysisCacheRef = useRef<Map<string, ResumeAnalysisData>>(new Map());
  const mountedRef = useRef(true);
  const analyzeAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    const controller = new AbortController();
    fetchResumes(true, controller.signal);

    const handleResumesUpdated = (e: Event) => {
      const detail = (e as CustomEvent<{ source?: string }>).detail;
      if (detail?.source === "dropzone") {
        return;
      }
      fetchResumes(false);
    };

    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === "last_resume_update") {
        fetchResumes(false);
      }
    };

    window.addEventListener("resumes_updated", handleResumesUpdated);
    window.addEventListener("storage", handleStorageChange);

    return () => {
      mountedRef.current = false;
      controller.abort();
      analyzeAbortRef.current?.abort();
      window.removeEventListener("resumes_updated", handleResumesUpdated);
      window.removeEventListener("storage", handleStorageChange);
    };
  }, []);

  const fetchResumes = async (hydrateLatest: boolean = false, signal?: AbortSignal) => {
    setIsLoadingList(true);
    try {
      const [data, latest] = await Promise.all([
        apiFetch<{ resumes: ResumeItem[]; total_count: number }>(
          `/resume/my-resumes?t=${Date.now()}`,
          { cache: "no-store", signal }
        ),
        hydrateLatest
          ? apiFetch<ResumeAnalysisData | null>(`/resume/latest/analysis?t=${Date.now()}`, {
              cache: "no-store",
              signal,
            }).catch(() => null)
          : Promise.resolve<ResumeAnalysisData | null | undefined>(undefined),
      ]);
      if (!mountedRef.current || signal?.aborted) return;

      const list = data.resumes || [];
      setResumes(list);

      const completedAnalysisIds = new Set<string>();
      if (latest && latest.resume_id) {
        analysisCacheRef.current.set(latest.resume_id, latest);
        completedAnalysisIds.add(latest.resume_id);
        setSelectedAnalysisData(latest);
        setSelectedAnalysisId(latest.resume_id);
      }

      // If /resume/latest/analysis confirmed zero analyses exist, skip all per-resume probes
      // (prevents 404 console/network noise on newly extracted resumes).
      if (latest !== null) {
        const remainingVerified = list.filter(
          (resume) =>
            resume.extraction_status === "completed" &&
            resume.verification_status === "verified" &&
            !completedAnalysisIds.has(resume.id) &&
            !analysisCacheRef.current.has(resume.id)
        );
        for (const r of list) {
          if (analysisCacheRef.current.has(r.id)) {
            completedAnalysisIds.add(r.id);
          }
        }
        if (remainingVerified.length > 0) {
          const checks = await Promise.all(
            remainingVerified.map(async (resume) => {
              try {
                const item = await apiFetch<ResumeAnalysisData>(
                  `/resume/${resume.id}/analysis`,
                  { cache: "no-store", signal }
                );
                if (item && item.resume_id) {
                  analysisCacheRef.current.set(resume.id, item);
                  return resume.id;
                }
                return null;
              } catch {
                return null;
              }
            })
          );
          if (!mountedRef.current || signal?.aborted) return;
          for (const id of checks) {
            if (id) completedAnalysisIds.add(id);
          }
        }
      }

      setAnalyzedIds(completedAnalysisIds);
    } catch (err: any) {
      if (!mountedRef.current || err?.name === "AbortError") return;
      setError(err.message || "Failed to load resumes.");
    } finally {
      if (mountedRef.current) {
        setIsLoadingList(false);
      }
    }
  };

  const handleFile = async (file: File) => {
    setError(null);
    setWarningNotice(null);
    setSuccess(null);

    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext !== "pdf" && ext !== "docx") {
      setError("Invalid file type. Only PDF (.pdf) and DOCX (.docx) files are supported.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setError("File size exceeds maximum allowed limit of 5 MB.");
      return;
    }

    if (resumes.length >= 5) {
      setError("Maximum limit of 5 uploaded resumes reached. Delete an existing resume first.");
      return;
    }

    setIsUploading(true);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${getApiBaseUrl()}/resume/upload`, {
        method: "POST",
        body: formData,
        credentials: "include",
      });

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || "Upload failed.");
      }

      const uploadedResume: ResumeItem = await response.json();
      setResumes((prev) => [uploadedResume, ...prev]);
      setSuccess(
        `Resume '${uploadedResume.original_filename}' uploaded. Click 'Extract & Verify' to check document validity.`
      );
      if (typeof window !== "undefined") {
        window.dispatchEvent(
          new CustomEvent("resumes_updated", {
            detail: { source: "dropzone", action: "upload", resume: uploadedResume },
          })
        );
        localStorage.setItem("last_resume_update", Date.now().toString());
      }
    } catch (err: any) {
      setError(err.message || "An error occurred during resume upload.");
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleExtractText = async (resumeId: string) => {
    if (inFlightExtractRef.current.has(resumeId) || extractingId === resumeId) {
      return;
    }
    setError(null);
    setWarningNotice(null);
    setSuccess(null);
    inFlightExtractRef.current.add(resumeId);
    setExtractingId(resumeId);

    try {
      const extracted = await apiFetch<ResumeItem>(`/resume/${resumeId}/extract-text`, {
        method: "POST",
      });

      setResumes((prev) =>
        prev.map((resume) =>
          resume.id === resumeId
            ? {
                ...resume,
                extraction_status: extracted.extraction_status,
                verification_status: extracted.verification_status,
                verification_details_json: extracted.verification_details_json,
                character_count: extracted.character_count,
                word_count: extracted.word_count,
              }
            : resume
        )
      );

      if (extracted.verification_status === "verified") {
        setSuccess("Resume text extracted and document verified successfully.");
      } else if (extracted.verification_status === "rejected") {
        setError(
          extracted.verification_details_json?.reason ||
            "Document verification rejected this file as a non-resume or invalid document."
        );
      } else if (extracted.verification_status === "needs_review") {
        setError(
          extracted.verification_details_json?.reason ||
            "Document flagged as ambiguous (needs review) and cannot be analyzed yet."
        );
      } else {
        setSuccess("Resume text extracted.");
      }

      if (typeof window !== "undefined") {
        window.dispatchEvent(
          new CustomEvent("resumes_updated", { detail: { source: "dropzone", action: "extract", resumeId } })
        );
      }
    } catch (err: any) {
      setError(err.message || "Failed to extract resume text.");
      await fetchResumes(false);
    } finally {
      inFlightExtractRef.current.delete(resumeId);
      setExtractingId(null);
    }
  };

  const handleAnalyzeResume = async (resumeId: string) => {
    if (inFlightAnalyzeRef.current.has(resumeId) || analyzingId === resumeId) {
      return;
    }
    setError(null);
    setWarningNotice(null);
    setSuccess(null);
    inFlightAnalyzeRef.current.add(resumeId);
    setAnalyzingId(resumeId);
    const controller = new AbortController();
    analyzeAbortRef.current = controller;

    try {
      const query = selectedModel ? `?model=${encodeURIComponent(selectedModel)}` : "";
      const result = await apiFetch<ResumeAnalysisData>(`/resume/${resumeId}/analyze${query}`, {
        method: "POST",
        signal: controller.signal,
      });
      if (!mountedRef.current || controller.signal.aborted) {
        return;
      }

      analysisCacheRef.current.set(resumeId, result);
      setAnalyzedIds((prev) => {
        const updated = new Set(prev);
        updated.add(resumeId);
        return updated;
      });

      setSelectedAnalysisData(result);
      setSelectedAnalysisId(resumeId);
      setAnalysisRefreshKey(0);

      const v2 = result.quality_details_json?.v2_quality;
      const modeMeta = getAnalysisModeMeta({
        analysisMode: v2?.analysis_mode,
        modelUsed: v2?.model_used,
        fallbackReason: v2?.fallback_reason,
        scoringVersion: v2?.scoring_version,
        isAts: false,
      });
      if (modeMeta.tone === "hybrid") {
        setSuccess("Hybrid AI resume quality analysis completed using deterministic checks and validated Ollama insights.");
      } else {
        setWarningNotice(
          modeMeta.fallbackNotice ||
            "Completed using objective deterministic rules only (contextual AI unavailable)."
        );
      }
    } catch (err: any) {
      if (!mountedRef.current || err?.name === "AbortError") {
        return;
      }
      setError(err.message || "Failed to analyze resume.");
    } finally {
      if (analyzeAbortRef.current === controller) {
        analyzeAbortRef.current = null;
      }
      inFlightAnalyzeRef.current.delete(resumeId);
      if (mountedRef.current) {
        setAnalyzingId(null);
      }
    }
  };

  const handleDelete = async (resumeId: string) => {
    setError(null);
    setWarningNotice(null);
    setSuccess(null);
    try {
      await apiFetch(`/resume/${resumeId}`, { method: "DELETE" });
      analysisCacheRef.current.delete(resumeId);
      setAnalyzedIds((prev) => {
        const updated = new Set(prev);
        updated.delete(resumeId);
        return updated;
      });
      setResumes((prev) => prev.filter((r) => r.id !== resumeId));
      if (selectedAnalysisId === resumeId) {
        setSelectedAnalysisId(null);
        setSelectedAnalysisData(null);
      }
      if (typeof window !== "undefined") {
        window.dispatchEvent(
          new CustomEvent("resumes_updated", { detail: { source: "dropzone", action: "delete", resumeId } })
        );
        localStorage.setItem("last_resume_update", Date.now().toString());
      }
      setSuccess("Resume deleted successfully.");
    } catch (err: any) {
      setError(err.message || "Failed to delete resume.");
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return bytes + " Bytes";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
  };

  const renderVerificationBadge = (resume: ResumeItem) => {
    const status = resume.verification_status || "pending";
    if (status === "verified") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 font-bold bg-emerald-50 px-2.5 py-1 rounded-full border border-emerald-200">
          <ShieldCheck className="w-3 h-3" />
          Verified Resume
        </span>
      );
    }
    if (status === "rejected") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] text-red-700 font-bold bg-red-50 px-2.5 py-1 rounded-full border border-red-200">
          <ShieldAlert className="w-3 h-3" />
          Rejected
        </span>
      );
    }
    if (status === "needs_review") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] text-amber-800 font-bold bg-amber-50 px-2.5 py-1 rounded-full border border-amber-300">
          <AlertTriangle className="w-3 h-3" />
          Needs Review
        </span>
      );
    }
    if (resume.extraction_status === "completed") {
      return (
        <span className="text-[11px] text-[#123E63] font-bold bg-[#F0F5FA] px-2.5 py-1 rounded-full border border-[#BCD3E6]">
          Ready to Verify
        </span>
      );
    }
    return null;
  };

  return (
    <div className="space-y-6">
      {/* Upload Box */}
      <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h3 className="text-base font-bold text-[#202B38] flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-[#123E63]" />
            <span>Upload Student Resume File</span>
          </h3>

          <div className="flex items-center gap-2 text-xs">
            <label htmlFor="resume-model-select" className="text-[#8993A0] font-semibold">
              Local AI Model:
            </label>
            <select
              id="resume-model-select"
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

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 p-3.5 rounded-xl flex items-start gap-2 text-xs">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-500 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {warningNotice && (
          <div className="bg-amber-50 border border-amber-300 text-amber-900 p-3.5 rounded-xl flex items-start gap-2 text-xs">
            <AlertTriangle className="w-4 h-4 shrink-0 text-[#F5A623] mt-0.5" />
            <span>{warningNotice}</span>
          </div>
        )}

        {success && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 p-3.5 rounded-xl flex items-start gap-2 text-xs">
            <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 mt-0.5" />
            <span>{success}</span>
          </div>
        )}

        <AnalysisProgressBanner active={analyzingId !== null} mode="resume" />

        <div
          onDragEnter={handleDrag}
          onDragOver={handleDrag}
          onDragLeave={handleDrag}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-2xl p-8 sm:p-10 text-center cursor-pointer transition ${
            dragActive
              ? "border-[#F5A623] bg-[#FFF6E8]"
              : "border-[#BCD3E6] bg-[#F8F9FA] hover:border-[#123E63] hover:bg-[#F0F5FA]"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx"
            onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
            className="hidden"
          />

          {isUploading ? (
            <div className="flex flex-col items-center justify-center space-y-2 py-4">
              <Loader2 className="w-8 h-8 text-[#123E63] animate-spin" />
              <p className="text-[#202B38] text-xs font-bold">Uploading & Validating Document...</p>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center space-y-2">
              <div className="w-12 h-12 rounded-full bg-[#123E63]/10 flex items-center justify-center text-[#123E63]">
                <UploadCloud className="w-6 h-6" />
              </div>
              <div>
                <p className="text-[#202B38] font-bold text-sm">
                  Click to select or drag and drop your resume file
                </p>
                <p className="text-[#8993A0] text-xs mt-1">
                  Supported formats: PDF (.pdf) or Word (.docx) &bull; Maximum file size: 5 MB
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Uploaded Resumes List */}
      <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-4">
        <div className="flex items-center justify-between border-b border-[#E5E9EF] pb-3">
          <h3 className="text-base font-bold text-[#202B38] flex items-center gap-2">
            <FileText className="w-4 h-4 text-[#123E63]" />
            <span>Saved Resumes ({resumes.length} / 5)</span>
          </h3>
          <span className="text-xs text-[#8993A0]">Up to 5 stored drafts</span>
        </div>

        {isLoadingList ? (
          <div className="py-6 text-center text-[#8993A0] text-xs">Loading stored resumes...</div>
        ) : resumes.length === 0 ? (
          <div className="py-8 text-center text-[#8993A0] text-xs space-y-2">
            <FileText className="w-8 h-8 text-[#BCD3E6] mx-auto" />
            <p className="font-semibold text-[#202B38]">No resumes stored yet</p>
            <p>Upload your resume above to verify it and generate Hybrid AI Resume Quality evaluations.</p>
          </div>
        ) : (
          <div className="space-y-3">
            {resumes.map((resume) => {
              const isExtracted = resume.extraction_status === "completed";
              const verStatus = resume.verification_status || "pending";
              const isBlockedByVerification = verStatus === "rejected" || verStatus === "needs_review";
              const canAnalyze = isExtracted && !isBlockedByVerification;
              const isAnalyzingThis = analyzingId === resume.id;
              const isExtractingThis = extractingId === resume.id;

              return (
                <div
                  key={resume.id}
                  className="p-4 rounded-xl border border-[#E5E9EF] bg-[#F8F9FA] hover:bg-white hover:border-[#BCD3E6] transition space-y-2.5"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-10 h-10 rounded-xl bg-[#123E63] text-white flex items-center justify-center shrink-0 shadow-xs">
                        <FileText className="w-5 h-5 text-[#F5A623]" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-[#202B38] text-xs font-bold truncate max-w-[280px]">
                          {resume.original_filename}
                        </p>
                        <p className="text-[#8993A0] text-[11px] mt-0.5">
                          {formatBytes(resume.file_size)} &bull; Uploaded{" "}
                          {new Date(resume.created_at).toLocaleDateString()}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 self-end sm:self-auto">
                      {renderVerificationBadge(resume)}

                      {!isExtracted && (
                        <button
                          type="button"
                          onClick={() => handleExtractText(resume.id)}
                          disabled={isExtractingThis}
                          className="px-3 py-1.5 rounded-lg bg-[#123E63] hover:bg-[#0D3557] disabled:opacity-50 text-white text-xs font-bold transition flex items-center gap-1"
                        >
                          {isExtractingThis && <Loader2 className="w-3 h-3 animate-spin" />}
                          <span>Extract &amp; Verify</span>
                        </button>
                      )}

                      {canAnalyze && analyzedIds.has(resume.id) && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedAnalysisData(
                                analysisCacheRef.current.get(resume.id) ?? null
                              );
                              setAnalysisRefreshKey(0);
                              setSelectedAnalysisId(resume.id);
                            }}
                            className="px-3 py-1.5 rounded-lg bg-[#FFF6E8] hover:bg-[#FFECC7] text-[#B87400] border border-[#F5A623]/40 text-xs font-bold transition flex items-center gap-1"
                          >
                            <Sparkles className="w-3 h-3" />
                            <span>View Analysis</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleAnalyzeResume(resume.id)}
                            disabled={isAnalyzingThis}
                            className="px-3 py-1.5 rounded-lg bg-white hover:bg-[#F0F5FA] text-[#123E63] border border-[#BCD3E6] disabled:opacity-50 text-xs font-bold transition flex items-center gap-1"
                            title="Re-run Hybrid AI Resume Quality Analysis"
                          >
                            {isAnalyzingThis ? (
                              <Loader2 className="w-3 h-3 animate-spin" />
                            ) : (
                              <RefreshCw className="w-3 h-3" />
                            )}
                            <span>{isAnalyzingThis ? "Analyzing..." : "Re-analyze"}</span>
                          </button>
                        </>
                      )}

                      {canAnalyze && !analyzedIds.has(resume.id) && (
                        <button
                          type="button"
                          onClick={() => handleAnalyzeResume(resume.id)}
                          disabled={isAnalyzingThis}
                          className="px-3 py-1.5 rounded-lg bg-[#F5A623] hover:bg-[#E09212] disabled:opacity-50 text-white text-xs font-bold transition flex items-center gap-1 shadow-xs"
                        >
                          {isAnalyzingThis && <Loader2 className="w-3 h-3 animate-spin" />}
                          <span>{isAnalyzingThis ? "Analyzing..." : "Analyze"}</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleDelete(resume.id)}
                        className="p-1.5 rounded-lg text-[#8993A0] hover:text-red-600 hover:bg-red-50 transition"
                        title="Delete resume"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>

                  {isBlockedByVerification && resume.verification_details_json?.reason && (
                    <div
                      className={`p-2.5 rounded-lg border text-[11px] flex items-start gap-2 ${
                        verStatus === "rejected"
                          ? "bg-red-50 border-red-200 text-red-700"
                          : "bg-amber-50 border-amber-200 text-amber-900"
                      }`}
                    >
                      <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                      <span>{resume.verification_details_json.reason}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Analysis Section Details */}
      {selectedAnalysisId && (
        <div className="bg-white rounded-2xl p-6 sm:p-7 shadow-card border border-[#E5E9EF] space-y-4">
          <div className="flex items-center justify-between border-b border-[#E5E9EF] pb-3">
            <h3 className="text-base font-bold text-[#202B38] flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#F5A623]" />
              <span>Resume Quality Evaluation</span>
            </h3>
            <button
              type="button"
              onClick={() => setSelectedAnalysisId(null)}
              className="text-xs font-semibold text-[#8993A0] hover:text-[#202B38]"
            >
              ✕ Close
            </button>
          </div>

          <ResumeAnalysis
            resumeId={selectedAnalysisId}
            refreshTrigger={analysisRefreshKey}
            initialAnalysis={selectedAnalysisData}
          />
        </div>
      )}
    </div>
  );
}
