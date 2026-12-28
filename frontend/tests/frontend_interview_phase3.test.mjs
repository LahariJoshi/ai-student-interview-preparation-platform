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
    if (specifier === "next/link") {
      return {
        __esModule: true,
        default: ({ href, children, ...rest }) =>
          React.createElement("a", { href, ...rest }, children),
      };
    }
    if (specifier.startsWith("@/types/")) return {};
    return require(specifier);
  };

  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, localRequire, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

test("MetricCards displays honest N/A when no interview exists and real Voice/Comm scores when present", () => {
  const { default: MetricCards } = loadTsxModule("src/components/dashboard/MetricCards.tsx");

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      data: {
        atsScore: null,
        codingSolved: 0,
        codingTotal: 222,
        codingAccuracy: 0,
        interviewCount: 0,
        interviewAvgScore: null,
        interviewCommunicationAvg: null,
        interviewVoiceFluencyAvg: null,
        readinessScore: 0,
      },
    })
  );
  assert.match(emptyHtml, /Avg:\s*N\/A/);
  assert.doesNotMatch(emptyHtml, /Avg:\s*0%/);

  const filledHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      data: {
        atsScore: 78,
        codingSolved: 10,
        codingTotal: 222,
        codingAccuracy: 80,
        interviewCount: 2,
        interviewAvgScore: 81.5,
        interviewCommunicationAvg: 79.0,
        interviewVoiceFluencyAvg: 88.2,
        readinessScore: 53.5,
      },
    })
  );
  assert.match(filledHtml, /Avg:\s*82%/);
  assert.match(filledHtml, /Voice:\s*88%/);
});

test("ReadinessSidePanel displays honest Pending and real Communication / Voice Fluency metrics", () => {
  const { default: ReadinessSidePanel } = loadTsxModule("src/components/dashboard/ReadinessSidePanel.tsx");

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ReadinessSidePanel, {
      score: 0,
      atsScore: null,
      codingAccuracy: 0,
      interviewScore: null,
      interviewCommunicationAvg: null,
      interviewVoiceFluencyAvg: null,
    })
  );
  assert.match(emptyHtml, /Interview Communication/);
  assert.match(emptyHtml, /Voice Fluency/);
  assert.match(emptyHtml, /Pending/);

  const populatedHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ReadinessSidePanel, {
      score: 64,
      atsScore: 72,
      codingAccuracy: 70,
      interviewScore: 84,
      interviewCommunicationAvg: 81,
      interviewVoiceFluencyAvg: 87,
    })
  );
  assert.match(populatedHtml, /64%/);
  assert.match(populatedHtml, /81%/);
  assert.match(populatedHtml, /87%/);
});

test("InterviewTimer computes remaining time from server expiresAt and handles expired sessions", () => {
  const { default: InterviewTimer } = loadTsxModule("src/components/interview/InterviewTimer.tsx");
  const serverNow = new Date("2026-12-28T10:00:00.000Z");
  const expiresFuture = new Date("2026-12-28T10:12:05.000Z");

  const futureHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(InterviewTimer, {
      sessionId: "sess-1",
      totalMinutes: 15,
      serverTime: serverNow.toISOString(),
      expiresAt: expiresFuture.toISOString(),
    })
  );
  assert.match(futureHtml, /12:05/);

  const expiredHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(InterviewTimer, {
      sessionId: "sess-2",
      totalMinutes: 15,
      serverTime: serverNow.toISOString(),
      expiresAt: new Date("2026-12-28T09:59:00.000Z").toISOString(),
    })
  );
  assert.match(expiredHtml, /0:00/);
});

test("Results and History pages include required Phase 3 rubric, voice, trend, and filter UI", () => {
  const resultsSrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/interview/[sessionId]/results/page.tsx"),
    "utf-8"
  );
  assert.match(resultsSrc, /Rubric Criteria Scores/);
  assert.match(resultsSrc, /scoring_breakdown/);
  assert.match(resultsSrc, /Concepts to Revise/);
  assert.match(resultsSrc, /Voice Delivery Analysis/);
  assert.match(resultsSrc, /Auto-Ended \(Time Expired\)/);
  assert.match(resultsSrc, /duration_seconds_used/);

  const historySrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/interview/history/page.tsx"),
    "utf-8"
  );
  assert.match(historySrc, /Technical Avg/);
  assert.match(historySrc, /Communication Avg/);
  assert.match(historySrc, /Voice Fluency Avg/);
  assert.match(historySrc, /Session Score Trend/);
  assert.match(historySrc, /In Progress/);
  assert.match(historySrc, /role="alert"/);
});
