export type DisplayAnalysisMode = "hybrid" | "offline_fallback" | "deterministic";

export interface AnalysisModeMeta {
  mode: DisplayAnalysisMode;
  badgeLabel: string;
  title: string;
  description: string;
  tone: "hybrid" | "warning" | "neutral";
  fallbackNotice: string | null;
}

/**
 * Translate raw backend fallback strings into concise, student-friendly messages
 * without exposing Python exception classes, stack traces, or host URLs.
 */
export function sanitizeFallbackReason(rawReason?: string | null): string {
  const clean = (rawReason || "").trim();
  if (!clean) {
    return "Local contextual AI was unavailable during this run.";
  }

  const lower = clean.toLowerCase();

  if (lower.includes("configured as 'offline'") || lower.includes("offline mode")) {
    return "Local contextual AI is currently turned off in offline mode.";
  }
  if (lower.includes("queue wait") || lower.includes("busy")) {
    return "Local AI was busy processing another request and reached its queue limit.";
  }
  if (lower.includes("timed out") || lower.includes("timeout")) {
    return "Local AI took longer than the allowed time budget, so deterministic results were returned.";
  }
  if (lower.includes("unsupported claims") || lower.includes("evidence validation")) {
    return "AI-generated observations did not pass strict resume evidence verification.";
  }
  if (lower.includes("invalid json") || lower.includes("validationerror") || lower.includes("malformed")) {
    return "Local AI returned an unusable response format.";
  }
  if (lower.includes("not installed") || lower.includes("not in the approved")) {
    return "The requested local AI model is not installed on this system.";
  }
  if (
    lower.includes("unavailable") ||
    lower.includes("connect") ||
    lower.includes("refused") ||
    lower.includes("no installed models")
  ) {
    return "Local Ollama service could not be reached.";
  }

  return "Local contextual AI could not complete this run, so deterministic scoring was used.";
}

export function getAnalysisModeMeta(params: {
  analysisMode?: string | null;
  modelUsed?: string | null;
  fallbackReason?: string | null;
  scoringVersion?: string | null;
  isAts?: boolean;
}): AnalysisModeMeta {
  const rawMode = (params.analysisMode || "").trim().toLowerCase();
  const reasonLower = (params.fallbackReason || "").trim().toLowerCase();
  const isOfflineConfig = reasonLower.includes("configured as 'offline'");
  const targetName = params.isAts ? "ATS match" : "Resume Quality";

  if (rawMode === "hybrid" || rawMode === "ollama") {
    const modelLabel = params.modelUsed ? ` (${params.modelUsed})` : "";
    return {
      mode: "hybrid",
      badgeLabel: `Hybrid AI${modelLabel}`,
      title: "Hybrid AI Analysis",
      description: `Combines objective deterministic ${targetName} rules with evidence-validated local AI insights.`,
      tone: "hybrid",
      fallbackNotice: null,
    };
  }

  if (
    rawMode === "deterministic" ||
    isOfflineConfig ||
    (!rawMode && !params.fallbackReason && params.scoringVersion === "ats-v1.0")
  ) {
    return {
      mode: "deterministic",
      badgeLabel: "Deterministic Analysis",
      title: "Deterministic Analysis",
      description: `Objective rule-based ${targetName} evaluation without contextual AI.`,
      tone: "neutral",
      fallbackNotice: isOfflineConfig
        ? "Contextual AI is disabled in offline configuration. Showing objective rule-based results."
        : null,
    };
  }

  const sanitized = sanitizeFallbackReason(params.fallbackReason);
  return {
    mode: "offline_fallback",
    badgeLabel: "Offline Fallback (Deterministic)",
    title: "Offline Fallback",
    description: `Objective deterministic ${targetName} results shown because contextual AI could not run.`,
    tone: "warning",
    fallbackNotice: `${sanitized} Showing objective deterministic ${targetName} results.`,
  };
}
