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
    if (specifier.startsWith("@/types/")) return {};
    return require(specifier);
  };

  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, localRequire, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

test("DEF-08: MetricCards renders dash when codingTotal is 0 instead of fabricated 25, and renders 500 when loaded", () => {
  const { default: MetricCards } = loadTsxModule("src/components/dashboard/MetricCards.tsx");

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      data: {
        atsScore: null,
        resumeQualityScore: null,
        codingSolved: 0,
        codingTotal: 0,
        codingAccuracy: 0,
        interviewCount: 0,
        interviewAvgScore: null,
        readinessScore: 0,
      },
      isLoading: false,
    })
  );
  assert.doesNotMatch(emptyHtml, /\/\s*25\b/);
  assert.match(emptyHtml, /\/\s*—/);

  const loadedHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      data: {
        atsScore: 80,
        resumeQualityScore: 85,
        codingSolved: 12,
        codingTotal: 500,
        codingAccuracy: 75,
        interviewCount: 1,
        interviewAvgScore: 70,
        readinessScore: 55,
      },
      isLoading: false,
    })
  );
  assert.match(loadedHtml, /\/\s*500/);

  const dashSrc = fs.readFileSync(path.join(frontendRoot, "src/app/dashboard/page.tsx"), "utf-8");
  assert.match(dashSrc, /isLoading=\{loading \|\| authLoading\}/);
});

test("DEF-06: QuestionDetails renders MIT attribution safely and blocks unsafe URL schemes", () => {
  const { default: QuestionDetails } = loadTsxModule("src/components/coding/QuestionDetails.tsx");

  const safeHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(QuestionDetails, {
      question: {
        id: "q-1",
        title: "Sample APPS Problem",
        slug: "sample-apps",
        description: "Desc",
        difficulty: "Easy",
        topic: "Math",
        constraints: "1 <= n <= 10",
        hints: [],
        starter_code: { python: "pass" },
        sample_test_cases: [],
        is_solved: false,
        source_attribution: {
          source_dataset: "codeparrot/apps",
          source_revision: "21e74ddf8de1a21436da12e3e653065c5213e9d1",
          source_split: "train",
          source_url: "https://codeforces.com/problemset/problem/1/A",
          license: "MIT",
          citation: "Hendrycks et al., APPS (NeurIPS 2021)",
        },
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    })
  );
  assert.match(safeHtml, /codeparrot\/apps/);
  assert.match(safeHtml, /MIT/);
  assert.match(safeHtml, /https:\/\/codeforces\.com\/problemset\/problem\/1\/A/);

  const xssHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(QuestionDetails, {
      question: {
        id: "q-2",
        title: "Bad URL Problem",
        slug: "bad-url",
        description: "Desc",
        difficulty: "Easy",
        topic: "Math",
        starter_code: { python: "pass" },
        sample_test_cases: [],
        source_attribution: {
          source_dataset: "codeparrot/apps",
          source_url: "javascript:alert(1)",
          license: "MIT",
        },
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    })
  );
  assert.doesNotMatch(xssHtml, /javascript:alert/);
});

test("DEF-07 & DEF-09: CodingPage tab sync and CodeEditor empty-draft removal & comment-string tokenization", () => {
  const codingPageSrc = fs.readFileSync(path.join(frontendRoot, "src/app/coding/page.tsx"), "utf-8");
  assert.match(codingPageSrc, /useSearchParams/);
  assert.match(codingPageSrc, /setActiveTab\("problems"\)/);

  const editorSrc = fs.readFileSync(path.join(frontendRoot, "src/components/coding/CodeEditor.tsx"), "utf-8");
  assert.match(editorSrc, /if\s*\(!code\s*\|\|\s*code\s*===\s*starter\)/);
  assert.match(editorSrc, /window\.localStorage\.removeItem\(key\)/);

  // Verify CodeEditor highlightCode single-pass alternation handles '#' and '//' inside string literals
  const { highlightCode } = loadTsxModule("src/components/coding/CodeEditor.tsx");
  const pyHtml = highlightCode('url = "http://x#y" # real comment', "python");
  assert.match(pyHtml, /<span class="text-\[#98C379\]">"http:\/\/x#y"<\/span>/);
  assert.match(pyHtml, /<span class="text-\[#6A8BA6\] italic"># real comment<\/span>/);

  const jsHtml = highlightCode('const u = "https://example.com"; // comment', "javascript");
  assert.match(jsHtml, /<span class="text-\[#98C379\]">"https:\/\/example\.com"<\/span>/);
  assert.match(jsHtml, /<span class="text-\[#6A8BA6\] italic">\/\/ comment<\/span>/);
});
