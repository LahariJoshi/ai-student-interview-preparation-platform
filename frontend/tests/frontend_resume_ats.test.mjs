import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const require = createRequire(path.join(frontendRoot, "package.json"));

const ts = require("typescript");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const LucideIcons = require("lucide-react");

function loadTsxModule(relPath, mocks = {}) {
  const absPath = path.join(frontendRoot, relPath);
  const source = fs.readFileSync(absPath, "utf-8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      jsx: ts.JsxEmit.ReactJSX,
      esModuleInterop: true,
    },
  });

  const mod = { exports: {} };
  const localRequire = (specifier) => {
    if (specifier in mocks) return mocks[specifier];
    if (specifier === "react") return React;
    if (specifier === "react/jsx-runtime") return require("react/jsx-runtime");
    if (specifier === "lucide-react") return LucideIcons;
    if (specifier === "@/components/shared/SuggestionList") {
      return loadTsxModule("src/components/shared/SuggestionList.tsx", mocks);
    }
    if (specifier === "@/lib/api") {
      return mocks["@/lib/api"] || loadTsxModule("src/lib/api.ts", mocks);
    }
    if (specifier === "@/lib/analysisMode") {
      return mocks["@/lib/analysisMode"] || loadTsxModule("src/lib/analysisMode.ts", mocks);
    }
    if (specifier.startsWith("@/types/")) return {};
    return require(specifier);
  };

  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, localRequire, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

test("SuggestionList renders all required 6 suggestion fields and empty state", () => {
  const { default: SuggestionList } = loadTsxModule("src/components/shared/SuggestionList.tsx");

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(SuggestionList, { suggestions: [], emptyMessage: "All clear!" })
  );
  assert.match(emptyHtml, /All clear!/);

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(SuggestionList, {
      suggestions: [
        {
          problem_identified: "Project bullet is vague",
          why_it_matters: "Interviewers look for concrete stack evidence",
          resume_evidence: "Worked on machine learning project.",
          suggested_improvement: "State the model, dataset prep, and your role.",
          priority: "high",
          requires_user_input: true,
          missing_info_prompt: "Which model and libraries did you use?",
          rewritten_example: null,
        },
      ],
    })
  );

  assert.match(html, /Project bullet is vague/);
  assert.match(html, /Interviewers look for concrete stack evidence/);
  assert.match(html, /Worked on machine learning project\./);
  assert.match(html, /State the model, dataset prep, and your role\./);
  assert.match(html, /high/i);
  assert.match(html, /Input Needed/);
  assert.match(html, /Which model and libraries did you use\?/);
});

test("ATSResult renders Hybrid AI v2 breakdown, fallback banner, and insufficient JD warning", () => {
  const { default: ATSResult } = loadTsxModule("src/components/ats/ATSResult.tsx");

  const hybridHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ATSResult, {
      result: {
        analysis_id: "a1",
        resume_id: "r1",
        job_description_id: "j1",
        analysis_status: "completed",
        keyword_match_mode: "taxonomy",
        has_recognized_jd_skills: true,
        ats_score: 84,
        formatting_score: 90,
        keyword_match_score: 80,
        semantic_similarity_score: 82,
        action_impact_score: 78,
        matched_skills: ["python", "fastapi"],
        missing_skills: ["kubernetes"],
        analyzed_at: "2026-12-11T09:00:00Z",
        scoring_version: "ats-v2.0",
        analysis_mode: "hybrid",
        model_used: "qwen3:4b",
        role_alignment_summary: "Strong backend alignment with Python and FastAPI.",
        pillar_breakdown: {
          required_and_relevant_skills: { label: "Required & Relevant Skills", weight_pct: 35, score: 85, weighted_points: 29.75, source: "hybrid" },
          domain_and_role_relevance: { label: "Domain & Role Relevance", weight_pct: 30, score: 82, weighted_points: 24.6, source: "hybrid" },
          ats_parseability: { label: "ATS Parseability", weight_pct: 20, score: 90, weighted_points: 18.0, source: "deterministic" },
          impact_and_evidence: { label: "Impact & Evidence", weight_pct: 15, score: 78, weighted_points: 11.7, source: "hybrid" },
        },
        skill_analysis: {
          matched_skills: ["python", "fastapi"],
          missing_skills: ["kubernetes"],
          required_skills: ["python", "fastapi"],
          preferred_skills: ["kubernetes"],
          matched_required: ["python", "fastapi"],
          missing_required: [],
          matched_preferred: [],
          missing_preferred: ["kubernetes"],
          demonstrated_matched_skills: ["python"],
          listed_only_matched_skills: ["fastapi"],
          contextual_items: [],
        },
        formatting_feedback: {
          strengths: ["All core resume sections are present."],
          issues: [],
        },
        suggestions: [],
      },
    })
  );

  assert.match(hybridHtml, /84/);
  assert.match(hybridHtml, /ats-v2\.0/);
  assert.match(hybridHtml, /Hybrid AI \(qwen3:4b\)/);
  assert.match(hybridHtml, /Required &amp; Relevant Skills/);
  assert.match(hybridHtml, /35%/);
  assert.match(hybridHtml, /python • Applied/);
  assert.match(hybridHtml, /kubernetes \(Preferred\)/);

  const fallbackHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ATSResult, {
      result: {
        analysis_id: "a2",
        resume_id: "r1",
        job_description_id: "j1",
        analysis_status: "completed",
        ats_score: 72,
        formatting_score: 85,
        keyword_match_score: 70,
        semantic_similarity_score: 68,
        action_impact_score: 65,
        matched_skills: ["python"],
        missing_skills: ["docker"],
        analyzed_at: "2026-12-11T09:05:00Z",
        scoring_version: "ats-v2.0",
        analysis_mode: "offline_fallback",
        model_used: null,
        fallback_reason: "Local Ollama server is unavailable",
      },
    })
  );
  assert.match(fallbackHtml, /Offline Fallback \(Deterministic\)/);
  assert.match(fallbackHtml, /Local Ollama service could not be reached/);

  const insuffHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ATSResult, {
      result: {
        analysis_id: "a3",
        resume_id: "r1",
        job_description_id: "j2",
        analysis_status: "insufficient_jd_signal",
        keyword_match_mode: "insufficient_jd_signal",
        ats_score: null,
        formatting_score: 88,
        keyword_match_score: null,
        semantic_similarity_score: 30,
        action_impact_score: 60,
        matched_skills: [],
        missing_skills: [],
        analyzed_at: "2026-12-11T09:10:00Z",
        insufficient_jd_reason: "JD contains too few recognized role skills.",
      },
    })
  );
  assert.match(insuffHtml, /Insufficient Job Description Information/);
  assert.match(insuffHtml, /Score Unavailable/);
  assert.match(insuffHtml, /JD contains too few recognized role skills\./);
});

test("apiFetch surfaces HTTP 409, 422, and malformed JSON errors cleanly", async () => {
  const { apiFetch, ApiError } = loadTsxModule("src/lib/api.ts");
  const originalFetch = globalThis.fetch;

  try {
    globalThis.fetch = async () => ({
      ok: false,
      status: 409,
      statusText: "Conflict",
      text: async () => JSON.stringify({ detail: "An analysis is already in progress for this resume." }),
    });

    await assert.rejects(
      () => apiFetch("/resume/123/analyze", { method: "POST" }),
      (err) => err instanceof ApiError && err.status === 409 && /already in progress/.test(err.message)
    );

    globalThis.fetch = async () => ({
      ok: false,
      status: 422,
      statusText: "Unprocessable Entity",
      text: async () => JSON.stringify({ detail: "Document verification rejected: non-resume." }),
    });

    await assert.rejects(
      () => apiFetch("/ats/analyze", { method: "POST" }),
      (err) => err instanceof ApiError && err.status === 422 && /rejected/.test(err.message)
    );

    globalThis.fetch = async () => ({
      ok: false,
      status: 422,
      statusText: "Unprocessable Entity",
      text: async () =>
        JSON.stringify({
          detail: [
            { loc: ["body", "job_description_id"], msg: "Input should be a valid UUID" },
            { loc: ["body", "resume_id"], msg: "Field required" },
          ],
        }),
    });

    await assert.rejects(
      () => apiFetch("/ats/analyze", { method: "POST" }),
      (err) =>
        err instanceof ApiError &&
        err.status === 422 &&
        err.message === "job_description_id: Input should be a valid UUID; resume_id: Field required"
    );

    globalThis.fetch = async () => ({
      ok: true,
      status: 200,
      statusText: "OK",
      text: async () => "",
    });
    const emptyResult = await apiFetch("/resume/latest/analysis");
    assert.equal(emptyResult, null);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Resume and ATS UI components enforce duplicate-submit guards, verification gating, and no learning resources", () => {
  const dropzoneSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/resume/ResumeUploadDropzone.tsx"),
    "utf-8"
  );
  const selectorSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/ats/ResumeSelector.tsx"),
    "utf-8"
  );
  const atsPageSrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/ats/page.tsx"),
    "utf-8"
  );
  const resumeAnalysisSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/resume/ResumeAnalysis.tsx"),
    "utf-8"
  );

  assert.match(dropzoneSrc, /inFlightAnalyzeRef/);
  assert.match(dropzoneSrc, /inFlightExtractRef/);
  assert.match(dropzoneSrc, /verification_status/);
  assert.match(
    dropzoneSrc,
    /resume\.extraction_status\s*===\s*"completed"\s*&&\s*resume\.verification_status\s*===\s*"verified"/
  );
  assert.match(selectorSrc, /isResumeSelectableForATS/);
  assert.match(atsPageSrc, /inFlightRef/);
  assert.match(resumeAnalysisSrc, /Previous Quality Snapshots/);

  for (const src of [dropzoneSrc, selectorSrc, atsPageSrc, resumeAnalysisSrc]) {
    assert.doesNotMatch(src, /learning-resources|learningResources/i);
  }
});

test("Dashboard MetricCards and ReadinessSidePanel keep ATS Match and Resume Quality distinct", () => {
  const { default: MetricCards } = loadTsxModule("src/components/dashboard/MetricCards.tsx");
  const { default: ReadinessSidePanel } = loadTsxModule("src/components/dashboard/ReadinessSidePanel.tsx", {
    "next/link": ({ children, href }) => React.createElement("a", { href }, children),
  });

  const cardsHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      data: {
        atsScore: 78,
        resumeQualityScore: 86,
        codingSolved: 5,
        codingTotal: 20,
        codingAccuracy: 80,
        interviewCount: 2,
        interviewAvgScore: 74,
        readinessScore: 60,
      },
    })
  );
  assert.match(cardsHtml, /78%/);
  assert.match(cardsHtml, /Quality: 86%/);

  const panelHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ReadinessSidePanel, {
      score: 60,
      atsScore: null,
      resumeQualityScore: 86,
      codingAccuracy: 80,
      interviewScore: 74,
    })
  );
  assert.match(panelHtml, /Resume ATS Match/);
  assert.match(panelHtml, /Pending/);
  assert.match(panelHtml, /Resume Quality/);
  assert.match(panelHtml, /86%/);
});

test("sanitizeFallbackReason and getAnalysisModeMeta distinguish Hybrid AI, Offline Fallback, and Deterministic modes safely", () => {
  const { sanitizeFallbackReason, getAnalysisModeMeta } = loadTsxModule("src/lib/analysisMode.ts");

  const rawException =
    "Ollama request failed (ConnectError): [Errno 10061] Connect call failed ('127.0.0.1', 11434)";
  const clean = sanitizeFallbackReason(rawException);
  assert.doesNotMatch(clean, /ConnectError|10061|11434|127\.0\.0\.1/);
  assert.match(clean, /Ollama service could not be reached/i);

  const timeoutClean = sanitizeFallbackReason(
    "Ollama model execution exceeded 55.0s timeout budget."
  );
  assert.match(timeoutClean, /time budget/i);

  const hybridMeta = getAnalysisModeMeta({
    analysisMode: "hybrid",
    modelUsed: "gemma3:4b",
    fallbackReason: null,
    isAts: false,
  });
  assert.equal(hybridMeta.mode, "hybrid");
  assert.equal(hybridMeta.tone, "hybrid");
  assert.equal(hybridMeta.badgeLabel, "Hybrid AI (gemma3:4b)");
  assert.equal(hybridMeta.fallbackNotice, null);

  const fallbackMeta = getAnalysisModeMeta({
    analysisMode: "offline_fallback",
    modelUsed: null,
    fallbackReason: rawException,
    isAts: true,
  });
  assert.equal(fallbackMeta.mode, "offline_fallback");
  assert.equal(fallbackMeta.tone, "warning");
  assert.equal(fallbackMeta.badgeLabel, "Offline Fallback (Deterministic)");
  assert.ok(fallbackMeta.fallbackNotice);
  assert.doesNotMatch(fallbackMeta.fallbackNotice, /ConnectError|11434/);

  const detMeta = getAnalysisModeMeta({
    analysisMode: "offline_fallback",
    modelUsed: null,
    fallbackReason: "LLM_PROVIDER is configured as 'offline'.",
    isAts: false,
  });
  assert.equal(detMeta.mode, "deterministic");
  assert.equal(detMeta.tone, "neutral");
  assert.equal(detMeta.badgeLabel, "Deterministic Analysis");
});

test("ResumeAnalysis renders distinct badges and sanitized fallback messages without raw exceptions", () => {
  const { default: ResumeAnalysis } = loadTsxModule("src/components/resume/ResumeAnalysis.tsx", {
    "@/lib/api": { apiFetch: async () => null },
  });

  const baseData = {
    id: "ra-1",
    resume_id: "res-1",
    user_id: "u-1",
    analysis_status: "completed",
    quality_score: 84,
    sections_json: { skills: true, education: true, projects: true },
    skills_json: { programming_languages: ["Python"] },
    gaps_json: [],
    analyzed_at: "2026-12-25T09:00:00Z",
    created_at: "2026-12-25T09:00:00Z",
    updated_at: "2026-12-25T09:00:00Z",
  };

  const hybridHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ResumeAnalysis, {
      resumeId: "res-1",
      initialAnalysis: {
        ...baseData,
        quality_details_json: {
          v2_quality: {
            total_score: 84,
            scoring_version: "quality-v2.0",
            analysis_mode: "hybrid",
            model_used: "gemma3:4b",
            fallback_reason: null,
            pillar_scores: {},
            strengths: [],
            weaknesses: [],
            supporting_evidence: [],
            skill_evidence: {
              demonstrated_skills: ["Python"],
              listed_only_skills: [],
              unsupported_skill_claims: [],
              demonstrated_ratio: 1,
              items: [],
            },
            suggestions: [],
          },
        },
      },
    })
  );
  assert.match(hybridHtml, /Hybrid AI \(gemma3:4b\)/);

  const fallbackHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ResumeAnalysis, {
      resumeId: "res-1",
      initialAnalysis: {
        ...baseData,
        quality_details_json: {
          v2_quality: {
            total_score: 71,
            scoring_version: "quality-v2.0",
            analysis_mode: "offline_fallback",
            model_used: null,
            fallback_reason: "Ollama request failed (ReadTimeout): timed out at localhost:11434",
            pillar_scores: {},
            strengths: [],
            weaknesses: [],
            supporting_evidence: [],
            skill_evidence: {
              demonstrated_skills: [],
              listed_only_skills: [],
              unsupported_skill_claims: [],
              demonstrated_ratio: 0,
              items: [],
            },
            suggestions: [],
          },
        },
      },
    })
  );
  assert.match(fallbackHtml, /Offline Fallback \(Deterministic\)/);
  assert.match(fallbackHtml, /allowed time budget/);
  assert.doesNotMatch(fallbackHtml, /ReadTimeout|11434/);
});

test("Phase 4 UX guards prevent redundant post-analyze fetches and amber-style fallback notices", () => {
  const dropzoneSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/resume/ResumeUploadDropzone.tsx"),
    "utf-8"
  );
  const atsPageSrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/ats/page.tsx"),
    "utf-8"
  );
  const resumeSelectorSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/ats/ResumeSelector.tsx"),
    "utf-8"
  );

  // Dropzone caches analysis result instead of calling fetchResumes(false) after POST /analyze
  assert.match(dropzoneSrc, /analysisCacheRef/);
  assert.match(dropzoneSrc, /setWarningNotice/);
  assert.match(dropzoneSrc, /AbortController/);

  // ats/page.tsx updates history locally after POST /ats/analyze rather than calling loadPersistedATS()
  assert.doesNotMatch(atsPageSrc, /setAtsResult\(result\);\s*await loadPersistedATS\(\)/);
  assert.match(atsPageSrc, /AnalysisProgressBanner/);

  // ResumeSelector uses refs so auto-selection does not trigger a duplicate GET /my-resumes
  assert.match(resumeSelectorSrc, /selectedResumeIdRef/);
});
