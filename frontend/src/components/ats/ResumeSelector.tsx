"use client";

import React, { useEffect, useState, useCallback, useRef } from "react";
import { apiFetch } from "@/lib/api";
import { FileText, CheckCircle2, ShieldAlert, AlertTriangle } from "lucide-react";
import { ResumeItem } from "@/types/resume";

interface ResumeListResponse {
  resumes: ResumeItem[];
  total_count: number;
}

interface ResumeSelectorProps {
  selectedResumeId: string | null;
  onSelect: (resumeId: string | null) => void;
  onResumesLoaded?: (resumes: ResumeItem[]) => void;
}

function isResumeSelectableForATS(resume: ResumeItem): boolean {
  if (resume.extraction_status !== "completed") return false;
  const ver = resume.verification_status || "pending";
  return ver !== "rejected" && ver !== "needs_review";
}

export default function ResumeSelector({
  selectedResumeId,
  onSelect,
  onResumesLoaded,
}: ResumeSelectorProps) {
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const selectedResumeIdRef = useRef(selectedResumeId);
  const onSelectRef = useRef(onSelect);
  const onResumesLoadedRef = useRef(onResumesLoaded);
  const mountedRef = useRef(true);

  selectedResumeIdRef.current = selectedResumeId;
  onSelectRef.current = onSelect;
  onResumesLoadedRef.current = onResumesLoaded;

  const fetchResumes = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiFetch<ResumeListResponse>(`/resume/my-resumes?t=${Date.now()}`, {
        cache: "no-store",
        signal,
      });
      if (!mountedRef.current || signal?.aborted) return;

      const list = data.resumes || [];
      setResumes(list);
      onResumesLoadedRef.current?.(list);

      const eligibleResumes = list.filter(isResumeSelectableForATS);
      const currentSelected = selectedResumeIdRef.current;
      if (eligibleResumes.length === 0) {
        if (currentSelected !== null) {
          onSelectRef.current(null);
        }
      } else if (!currentSelected || !eligibleResumes.some((r) => r.id === currentSelected)) {
        onSelectRef.current(eligibleResumes[0].id);
      }
    } catch (err: any) {
      if (!mountedRef.current || err?.name === "AbortError") return;
      setError(err.message || "Failed to load resumes.");
      setResumes([]);
      onResumesLoadedRef.current?.([]);
      if (selectedResumeIdRef.current !== null) {
        onSelectRef.current(null);
      }
    } finally {
      if (mountedRef.current) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    const controller = new AbortController();
    fetchResumes(controller.signal);

    const handleResumesUpdated = () => {
      fetchResumes();
    };

    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === "last_resume_update") {
        fetchResumes();
      }
    };

    window.addEventListener("resumes_updated", handleResumesUpdated);
    window.addEventListener("storage", handleStorageChange);

    return () => {
      mountedRef.current = false;
      controller.abort();
      window.removeEventListener("resumes_updated", handleResumesUpdated);
      window.removeEventListener("storage", handleStorageChange);
    };
  }, [fetchResumes]);

  return (
    <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-4">
      <div className="flex items-center justify-between border-b border-[#E5E9EF] pb-3">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4 text-[#123E63]" />
          <h3 className="text-base font-bold text-[#202B38]">1. Select Verified Resume</h3>
        </div>
        <span className="text-xs text-[#8993A0]">{resumes.length} available</span>
      </div>

      {isLoading ? (
        <div className="py-6 text-center text-[#8993A0] text-xs">Loading resumes...</div>
      ) : error ? (
        <div className="p-3 rounded-xl bg-red-50 text-red-600 text-xs">{error}</div>
      ) : resumes.length === 0 ? (
        <div className="py-6 text-center text-[#8993A0] text-xs">
          No resumes uploaded yet. Go to Resume Analysis to upload and verify one.
        </div>
      ) : (
        <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1">
          {resumes.map((resume) => {
            const ver = resume.verification_status || "pending";
            const isSelectable = isResumeSelectableForATS(resume);
            const isSelected = isSelectable && selectedResumeId === resume.id;

            let statusBadge: React.ReactNode = null;
            if (resume.extraction_status !== "completed") {
              statusBadge = (
                <span className="text-[10px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full shrink-0">
                  Extract text first
                </span>
              );
            } else if (ver === "rejected") {
              statusBadge = (
                <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-red-700 bg-red-50 border border-red-200 px-2 py-0.5 rounded-full shrink-0">
                  <ShieldAlert className="w-3 h-3" />
                  Rejected
                </span>
              );
            } else if (ver === "needs_review") {
              statusBadge = (
                <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-amber-800 bg-amber-50 border border-amber-300 px-2 py-0.5 rounded-full shrink-0">
                  <AlertTriangle className="w-3 h-3" />
                  Needs Review
                </span>
              );
            } else if (isSelected) {
              statusBadge = <CheckCircle2 className="w-4 h-4 text-[#F5A623] shrink-0" />;
            }

            return (
              <div
                key={resume.id}
                onClick={() => {
                  if (isSelectable) {
                    onSelect(resume.id);
                  }
                }}
                aria-disabled={!isSelectable}
                title={
                  isSelectable
                    ? "Select verified resume for ATS analysis"
                    : resume.verification_details_json?.reason ||
                      "Resume must be text-extracted and verified before running ATS analysis"
                }
                className={`p-3 rounded-xl border transition flex items-center justify-between gap-2 text-xs ${
                  !isSelectable
                    ? "bg-[#F8F9FA] border-[#E5E9EF] opacity-65 cursor-not-allowed"
                    : isSelected
                      ? "bg-[#FFF6E8] border-[#F5A623] shadow-xs cursor-pointer"
                      : "bg-[#F8F9FA] border-[#E5E9EF] hover:border-[#BCD3E6] cursor-pointer"
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0 truncate">
                  <FileText className={`w-4 h-4 shrink-0 ${isSelected ? "text-[#F5A623]" : "text-[#123E63]"}`} />
                  <span className="font-bold text-[#202B38] truncate">{resume.original_filename}</span>
                </div>
                {statusBadge}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
