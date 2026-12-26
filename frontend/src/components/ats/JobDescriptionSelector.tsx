"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api";
import { Briefcase, CheckCircle2 } from "lucide-react";
import { JobDescription, JobDescriptionListResponse } from "@/types/ats";

interface JobDescriptionSelectorProps {
  selectedJobDescriptionId: string | null;
  onSelect: (jobDescriptionId: string | null) => void;
  refreshKey?: number;
  onJobDescriptionsLoaded?: (jobDescriptions: JobDescription[]) => void;
  externalJobDescriptions?: JobDescription[];
  externalLoading?: boolean;
  externalError?: string | null;
}

export default function JobDescriptionSelector({
  selectedJobDescriptionId,
  onSelect,
  refreshKey = 0,
  onJobDescriptionsLoaded,
  externalJobDescriptions,
  externalLoading,
  externalError,
}: JobDescriptionSelectorProps) {
  const [internalJobDescriptions, setInternalJobDescriptions] = useState<JobDescription[]>([]);
  const [internalLoading, setInternalLoading] = useState(externalJobDescriptions === undefined);
  const [internalError, setInternalError] = useState<string | null>(null);

  const selectedIdRef = useRef(selectedJobDescriptionId);
  const onSelectRef = useRef(onSelect);
  const onLoadedRef = useRef(onJobDescriptionsLoaded);
  const mountedRef = useRef(true);

  selectedIdRef.current = selectedJobDescriptionId;
  onSelectRef.current = onSelect;
  onLoadedRef.current = onJobDescriptionsLoaded;

  const isControlled = externalJobDescriptions !== undefined;
  const jobDescriptions = isControlled ? externalJobDescriptions : internalJobDescriptions;
  const isLoading = isControlled ? Boolean(externalLoading) : internalLoading;
  const error = isControlled ? externalError ?? null : internalError;

  const syncSelection = useCallback((list: JobDescription[]) => {
    const currentSelected = selectedIdRef.current;
    if (list.length === 0) {
      if (currentSelected !== null) {
        onSelectRef.current(null);
      }
    } else if (!currentSelected || !list.some((j) => j.id === currentSelected)) {
      onSelectRef.current(list[0].id);
    }
  }, []);

  const fetchJobDescriptions = useCallback(async (signal?: AbortSignal) => {
    setInternalLoading(true);
    setInternalError(null);
    try {
      const data = await apiFetch<JobDescriptionListResponse>(`/ats/job-descriptions?t=${Date.now()}`, {
        cache: "no-store",
        signal,
      });
      if (!mountedRef.current || signal?.aborted) return;
      const list = data.job_descriptions || [];
      setInternalJobDescriptions(list);
      onLoadedRef.current?.(list);
      syncSelection(list);
    } catch (err: any) {
      if (!mountedRef.current || err?.name === "AbortError") return;
      setInternalError(err.message || "Failed to load job descriptions.");
      setInternalJobDescriptions([]);
      onLoadedRef.current?.([]);
      if (selectedIdRef.current !== null) {
        onSelectRef.current(null);
      }
    } finally {
      if (mountedRef.current) {
        setInternalLoading(false);
      }
    }
  }, [syncSelection]);

  useEffect(() => {
    mountedRef.current = true;
    if (isControlled) {
      syncSelection(externalJobDescriptions || []);
      return () => {
        mountedRef.current = false;
      };
    }
    const controller = new AbortController();
    fetchJobDescriptions(controller.signal);
    return () => {
      mountedRef.current = false;
      controller.abort();
    };
  }, [isControlled, externalJobDescriptions, fetchJobDescriptions, syncSelection, refreshKey]);

  return (
    <div className="bg-white rounded-2xl p-6 shadow-card border border-[#E5E9EF] space-y-4">
      <div className="flex items-center justify-between border-b border-[#E5E9EF] pb-3">
        <div className="flex items-center gap-2">
          <Briefcase className="w-4 h-4 text-[#123E63]" />
          <h3 className="text-base font-bold text-[#202B38]">2. Select Target Role</h3>
        </div>
        <span className="text-xs text-[#8993A0]">{jobDescriptions.length} available</span>
      </div>

      {isLoading ? (
        <div className="py-6 text-center text-[#8993A0] text-xs">Loading roles...</div>
      ) : error ? (
        <div className="p-3 rounded-xl bg-red-50 text-red-600 text-xs">{error}</div>
      ) : jobDescriptions.length === 0 ? (
        <div className="py-6 text-center text-[#8993A0] text-xs">
          No job descriptions added yet. Add one in the form above.
        </div>
      ) : (
        <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1">
          {jobDescriptions.map((job) => {
            const isSelected = selectedJobDescriptionId === job.id;
            return (
              <div
                key={job.id}
                onClick={() => onSelect(job.id)}
                className={`p-3 rounded-xl border cursor-pointer transition flex items-center justify-between text-xs ${
                  isSelected
                    ? "bg-[#FFF6E8] border-[#F5A623] shadow-xs"
                    : "bg-[#F8F9FA] border-[#E5E9EF] hover:border-[#BCD3E6]"
                }`}
              >
                <div className="flex items-center gap-2.5 truncate">
                  <Briefcase className={`w-4 h-4 shrink-0 ${isSelected ? "text-[#F5A623]" : "text-[#123E63]"}`} />
                  <div className="truncate">
                    <span className="font-bold text-[#202B38] block truncate">{job.title}</span>
                    <span className="text-[10px] text-[#8993A0] truncate">{job.company_name || "Target Company"}</span>
                  </div>
                </div>
                {isSelected && (
                  <CheckCircle2 className="w-4 h-4 text-[#F5A623] shrink-0" />
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
