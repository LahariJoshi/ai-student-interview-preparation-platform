"use client";

import React, { useEffect, useState } from "react";
import { Loader2, ShieldCheck } from "lucide-react";

interface AnalysisProgressBannerProps {
  active: boolean;
  mode: "resume" | "ats";
}

const RESUME_STAGES = [
  "Checking verified structure, sections, and skill evidence...",
  "Running local Ollama (gemma3:4b) contextual review...",
  "Validating grounded evidence quotes and finalizing pillars...",
];

const ATS_STAGES = [
  "Computing keyword coverage, skill match, and semantic alignment...",
  "Running local Ollama (gemma3:4b) JD role-alignment review...",
  "Validating grounded ATS evidence and saving match breakdown...",
];

export default function AnalysisProgressBanner({ active, mode }: AnalysisProgressBannerProps) {
  const [elapsedSec, setElapsedSec] = useState(0);

  useEffect(() => {
    if (!active) {
      setElapsedSec(0);
      return;
    }
    setElapsedSec(0);
    const id = window.setInterval(() => {
      setElapsedSec((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [active]);

  if (!active) return null;

  const stages = mode === "ats" ? ATS_STAGES : RESUME_STAGES;
  const stageIdx = elapsedSec < 3 ? 0 : elapsedSec < 25 ? 1 : 2;

  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-[#BCD3E6] bg-[#F0F5FA] px-4 py-3 text-xs text-[#123E63] space-y-2"
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 font-bold">
          <Loader2 className="w-4 h-4 animate-spin text-[#123E63] shrink-0" />
          <span>{stages[stageIdx]}</span>
        </div>
        <span className="text-[11px] font-semibold text-[#5A6B7F] tabular-nums shrink-0">
          {elapsedSec}s elapsed
        </span>
      </div>
      <div className="flex items-center justify-between gap-2 text-[11px] text-[#5A6B7F]">
        <span className="inline-flex items-center gap-1">
          <ShieldCheck className="w-3.5 h-3.5 text-[#123E63]" />
          Local CPU inference typically takes 20–50 seconds; automatic deterministic fallback triggers if unavailable.
        </span>
        <span>Step {stageIdx + 1} / {stages.length}</span>
      </div>
    </div>
  );
}
