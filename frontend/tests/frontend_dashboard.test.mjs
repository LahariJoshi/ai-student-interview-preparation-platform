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

test("PerformanceFilterBar renders all required date periods and domain scopes", () => {
  const { default: PerformanceFilterBar } = loadTsxModule(
    "src/components/dashboard/PerformanceFilterBar.tsx"
  );

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceFilterBar, {
      period: "custom",
      customStartDate: "2026-12-01",
      customEndDate: "2026-12-29",
      domainScope: "all",
      filterInfo: {
        period: "custom",
        label: "Dec 01, 2026 - Dec 29, 2026",
        start_date: "2026-12-01",
        end_date: "2026-12-29",
        tz_offset: -330,
        is_filtered: true,
      },
      isLoading: false,
      onPeriodChange: () => {},
      onCustomRangeApply: () => {},
      onDomainScopeChange: () => {},
      onRefresh: () => {},
    })
  );

  for (const label of [
    "All Time",
    "Today",
    "Last 7 Days",
    "Last 30 Days",
    "Last 90 Days",
    "This Week",
    "This Month",
    "This Year",
    "Custom",
    "Apply Range",
    "All Activity",
    "Coding",
    "Interviews",
  ]) {
    assert.ok(html.includes(label), `Expected filter bar to include "${label}"`);
  }
});

test("PerformanceOverviewStats renders all required summary metrics accurately without mock fallbacks", () => {
  const { default: PerformanceOverviewStats } = loadTsxModule(
    "src/components/dashboard/PerformanceOverviewStats.tsx"
  );

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceOverviewStats, {
      isLoading: false,
      metrics: {
        ats_score: 70.4,
        ats_source: "ats_analysis",
        coding_solved: 5,
        coding_total: 500,
        coding_attempted: 7,
        coding_solve_rate: 1.0,
        coding_accuracy: 71.4,
        interview_count: 3,
        interview_avg_score: 78.5,
        readiness_score: 48.9,
        total_questions_attempted: 19,
        total_questions_solved: 14,
        correct_answers: 18,
        incorrect_answers: 7,
        accuracy_percentage: 72.0,
        overall_success_rate: 73.7,
        total_submissions: 31,
        average_score: 76.2,
        best_score: 100.0,
        current_streak_days: 4,
        longest_streak_days: 6,
        total_active_days: 10,
        all_time_active_days: 12,
        performance_improvement_pct: 12.5,
        accuracy_improvement_pp: 8.0,
        practice_time_seconds: 2700,
        has_reliable_time_data: true,
        ats_scans_count: 4,
        resume_analyses_count: 2,
      },
    })
  );

  assert.match(html, /19/);
  assert.match(html, /14/);
  assert.match(html, /18 \/ 7/);
  assert.match(html, /72\.0%/);
  assert.match(html, /Success rate: 73\.7%/);
  assert.match(html, /76\.2%/);
  assert.match(html, /Best: 100\.0%/);
  assert.match(html, /4d/);
  assert.match(html, /Longest streak: 6 days/);
  assert.match(html, /\+12\.5%/);
  assert.match(html, /45m/);
});

test("SkillDevelopmentChart renders leap-year Feb 2024 accurately, removes Baseline copy, and supports navigation", () => {
  const { default: SkillDevelopmentChart } = loadTsxModule(
    "src/components/dashboard/SkillDevelopmentChart.tsx"
  );

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(SkillDevelopmentChart, {
      isLoading: false,
      onMonthChange: () => {},
      data: {
        weeks: [
          {
            label: "Week 1",
            week_start: "2024-02-01",
            week_end: "2024-02-07",
            coding_proficiency: 0,
            interview_fluency: 0,
            coding_count: 0,
            interview_count: 0,
          },
          {
            label: "Week 2",
            week_start: "2024-02-08",
            week_end: "2024-02-14",
            coding_proficiency: 0,
            interview_fluency: 0,
            coding_count: 0,
            interview_count: 0,
          },
          {
            label: "Week 3",
            week_start: "2024-02-15",
            week_end: "2024-02-21",
            coding_proficiency: 0,
            interview_fluency: 0,
            coding_count: 0,
            interview_count: 0,
          },
          {
            label: "Week 4",
            week_start: "2024-02-22",
            week_end: "2024-02-28",
            coding_proficiency: 0,
            interview_fluency: 0,
            coding_count: 0,
            interview_count: 0,
          },
        ],
        calendar: {
          month_name: "February",
          year: 2024,
          month: 2,
          days_in_month: 29,
          first_weekday: 3, // Thursday
          today_date: "2024-02-29",
          active_days: [
            {
              day: 29,
              date: "2024-02-29",
              activity_type: "coding_practice",
              coding_count: 2,
              interview_count: 0,
              total_activities: 2,
              intensity_level: 2,
              attempts_count: 2,
              correct_count: 1,
              incorrect_count: 1,
              accuracy_percentage: 50.0,
            },
          ],
          month_summary: {
            active_days_count: 1,
            total_activities: 2,
            coding_submissions: 2,
            coding_accepted: 1,
            interview_sessions: 0,
            ats_scans: 0,
            resume_analyses: 0,
            attempts_count: 2,
            correct_count: 1,
            accuracy_percentage: 50.0,
            practice_time_seconds: 0,
          },
        },
      },
    })
  );

  assert.match(html, /February 2024/);
  assert.match(html, />29</);
  assert.match(html, /1 active day/);
  assert.match(html, /Previous Month/);
  assert.match(html, /Next Month/);
  assert.doesNotMatch(html, /Baseline curve shown/);
  assert.match(html, /No weekly activity recorded yet/);
});

test("PreparationProgressChart renders 0% Y-axis tick, range selector, and accurate tooltips", () => {
  const { default: PreparationProgressChart } = loadTsxModule(
    "src/components/dashboard/PreparationProgressChart.tsx"
  );

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PreparationProgressChart, {
      isLoading: false,
      activeRange: "8w",
      onRangeChange: () => {},
      data: {
        scale_max: 50,
        periods: [
          {
            label: "W1",
            period_start: "2026-12-22",
            period_end: "2026-12-29",
            coding_score: 40,
            interview_score: 35,
            coding_pct: 80,
            interview_pct: 70,
            coding_submissions_count: 3,
            interview_sessions_count: 1,
            peak: true,
            peak_value: "75.0%",
          },
        ],
      },
    })
  );

  assert.match(html, /100%/);
  assert.match(html, /0%/);
  assert.match(html, /Peak 75%/);
  assert.match(html, /4W/);
  assert.match(html, /8W/);
  assert.match(html, /6M/);
});

test("PerformanceChartsSection renders daily, topic, difficulty, and comparison charts from API data", () => {
  const { default: PerformanceChartsSection } = loadTsxModule(
    "src/components/dashboard/PerformanceChartsSection.tsx"
  );

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceChartsSection, {
      domainScope: "all",
      dailyData: [
        {
          date: "2026-12-28",
          label: "Dec 28",
          attempts: 3,
          correct: 2,
          incorrect: 1,
          accuracy: 66.7,
          cumulative_accuracy: 66.7,
          avg_score: 80,
          coding_attempts: 3,
          coding_correct: 2,
          coding_incorrect: 1,
          coding_accuracy: 66.7,
          coding_cumulative_accuracy: 66.7,
          interview_attempts: 0,
          interview_correct: 0,
          interview_incorrect: 0,
          interview_accuracy: null,
          interview_cumulative_accuracy: null,
          total_activities: 3,
        },
      ],
      weeklyData: [],
      monthlyData: [],
      topicData: [
        {
          topic: "Dynamic Programming",
          source: "coding",
          questions_attempted: 2,
          questions_solved: 1,
          total_attempts: 3,
          correct_answers: 1,
          incorrect_answers: 2,
          accuracy_percentage: 33.3,
          solve_rate_percentage: 50.0,
          average_score: 50.0,
          proficiency_level: "Developing",
          strength_status: "weak",
        },
      ],
      difficultyData: [
        {
          difficulty: "Easy",
          source: "coding",
          total_available: 162,
          questions_attempted: 2,
          questions_solved: 2,
          total_attempts: 2,
          correct_answers: 2,
          incorrect_answers: 0,
          accuracy_percentage: 100.0,
          solve_rate_percentage: 100.0,
          average_score: 100.0,
        },
      ],
      languageData: [
        {
          language: "python",
          submissions_count: 5,
          accepted_count: 4,
          incorrect_count: 1,
          unique_solved: 3,
          pass_rate_pct: 80.0,
          average_score: 85.0,
        },
      ],
      comparison: {
        period_comparison: {
          id: "period_over_period",
          label: "Last 30 Days vs Prior 30 Days",
          current_label: "Nov 30 - Dec 29",
          previous_label: "Oct 31 - Nov 29",
          has_sufficient_data: true,
          current_attempts: 10,
          previous_attempts: 5,
          attempts_delta: 5,
          current_correct: 8,
          previous_correct: 3,
          current_accuracy: 80.0,
          previous_accuracy: 60.0,
          accuracy_delta_pp: 20.0,
          current_avg_score: 82.0,
          previous_avg_score: 65.0,
          score_delta_points: 17.0,
          score_improvement_pct: 26.2,
          current_active_days: 5,
          previous_active_days: 2,
          active_days_delta: 3,
          trend: "improved",
        },
        week_over_week: {
          id: "week_over_week",
          label: "This Week vs Previous Week",
          current_label: "Week of Dec 28",
          previous_label: "Week of Dec 21",
          has_sufficient_data: false,
          current_attempts: 2,
          previous_attempts: 0,
          attempts_delta: 2,
          current_correct: 2,
          previous_correct: 0,
          current_accuracy: 100.0,
          previous_accuracy: null,
          accuracy_delta_pp: null,
          current_avg_score: 100.0,
          previous_avg_score: null,
          score_delta_points: null,
          score_improvement_pct: null,
          current_active_days: 1,
          previous_active_days: 0,
          active_days_delta: 1,
          trend: "insufficient_data",
        },
        month_over_month: {
          id: "month_over_month",
          label: "This Month vs Previous Month",
          current_label: "Dec 2026",
          previous_label: "Nov 2026",
          has_sufficient_data: false,
          current_attempts: 2,
          previous_attempts: 0,
          attempts_delta: 2,
          current_correct: 2,
          previous_correct: 0,
          current_accuracy: 100.0,
          previous_accuracy: null,
          accuracy_delta_pp: null,
          current_avg_score: 100.0,
          previous_avg_score: null,
          score_delta_points: null,
          score_improvement_pct: null,
          current_active_days: 1,
          previous_active_days: 0,
          active_days_delta: 1,
          trend: "insufficient_data",
        },
      },
    })
  );

  assert.match(html, /Dynamic Programming/);
  assert.match(html, /33\.3%/);
  assert.match(html, /100\.0% accuracy/);
  assert.match(html, /python/i);
  assert.match(html, /\+20pp/);
  assert.match(html, /Low Baseline/);
});

test("PerformanceInsightsSection handles insufficient data honestly and renders real insights when sufficient", () => {
  const { default: PerformanceInsightsSection } = loadTsxModule(
    "src/components/dashboard/PerformanceInsightsSection.tsx"
  );

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceInsightsSection, {
      insights: {
        has_sufficient_data: false,
        minimum_data_message: "More practice data is required to generate reliable trend insights.",
        strongest_topics: [],
        weakest_topics: [],
        insights: [],
        suggested_priorities: [],
      },
      milestones: [],
    })
  );
  assert.match(emptyHtml, /More Practice Data Required/);
  assert.match(emptyHtml, /More practice data is required/);

  const populatedHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceInsightsSection, {
      insights: {
        has_sufficient_data: true,
        minimum_data_message: null,
        strongest_topics: [
          { topic: "Arrays", source: "coding", accuracy_percentage: 90, average_score: 92, attempts: 5, solved: 4 },
        ],
        weakest_topics: [
          { topic: "Graphs", source: "coding", accuracy_percentage: 30, average_score: 40, attempts: 3, solved: 1 },
        ],
        insights: [
          {
            id: "strongest-topic",
            category: "strength",
            severity: "positive",
            title: "Strongest Topic: Arrays",
            description: "Achieved 90.0% accuracy.",
            metric_value: "90%",
            cta_label: null,
            cta_href: null,
          },
        ],
        suggested_priorities: ["Review graph traversal patterns."],
      },
      milestones: [
        {
          id: "first-solve",
          title: "First Problem Solved",
          description: "Solved 1 problem",
          earned: true,
          progress_text: "1/1 solved",
          category: "coding",
        },
      ],
    })
  );
  assert.match(populatedHtml, /Strongest Topic: Arrays/);
  assert.match(populatedHtml, /Graphs/);
  assert.match(populatedHtml, /Review graph traversal patterns/);
  assert.match(populatedHtml, /First Problem Solved/);
});

test("DASH-017: RecommendationsPage and RecommendationCard use canonical types without NaN", () => {
  const recSrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/recommendations/page.tsx"),
    "utf-8"
  );
  const cardSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/recommendations/RecommendationCard.tsx"),
    "utf-8"
  );
  assert.match(recSrc, /from\s+"@\/types\/recommendations"/);
  assert.doesNotMatch(recSrc, /interface\s+WeakTopic/);
  assert.match(cardSrc, /item\.accuracy_percentage/);
  assert.match(cardSrc, /item\.questions_solved/);
  assert.match(cardSrc, /item\.questions_attempted/);
});


test("PerformanceDimensionsChart renders real 0-100% dimensions, Pending states, empty state, and loading state", () => {
  const { default: PerformanceDimensionsChart } = loadTsxModule(
    "src/components/dashboard/PerformanceDimensionsChart.tsx"
  );

  const loadingHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceDimensionsChart, {
      metrics: null,
      isLoading: true,
    })
  );
  assert.match(loadingHtml, /animate-pulse/);

  const emptyHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceDimensionsChart, {
      metrics: {
        ats_score: null,
        ats_source: null,
        resume_quality_score: null,
        coding_solved: 0,
        coding_total: 500,
        coding_attempted: 0,
        coding_solve_rate: 0,
        coding_accuracy: null,
        interview_count: 0,
        interview_avg_score: null,
        interview_communication_avg: null,
        interview_voice_fluency_avg: null,
        readiness_score: 0,
      },
      isLoading: false,
    })
  );
  assert.match(emptyHtml, /No Diagnostic Scores Recorded Yet/);
  assert.match(emptyHtml, /href="\/resume"/);
  assert.match(emptyHtml, /href="\/coding"/);
  assert.match(emptyHtml, /href="\/interview"/);

  const populatedHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PerformanceDimensionsChart, {
      isLoading: false,
      metrics: {
        ats_score: 78,
        ats_source: "ats_analysis",
        resume_quality_score: 85,
        coding_solved: 5,
        coding_total: 500,
        coding_attempted: 7,
        coding_solve_rate: 1.0,
        coding_accuracy: 71.4,
        interview_count: 3,
        interview_avg_score: 82,
        interview_communication_avg: 79,
        interview_voice_fluency_avg: null,
        readiness_score: 54.6,
      },
    })
  );
  assert.match(populatedHtml, /Performance Dimensions/);
  assert.match(populatedHtml, /Resume ATS Match/);
  assert.match(populatedHtml, /78%/);
  assert.match(populatedHtml, /Resume Quality/);
  assert.match(populatedHtml, /85%/);
  assert.match(populatedHtml, /Coding Attempt Accuracy/);
  assert.match(populatedHtml, /71%/);
  assert.match(populatedHtml, /5\/7 attempted solved · 1\.0% of 500 bank/);
  assert.match(populatedHtml, /Mock Interview Delivery/);
  assert.match(populatedHtml, /82%/);
  assert.match(populatedHtml, /Interview Communication/);
  assert.match(populatedHtml, /79%/);
  assert.match(populatedHtml, /Voice Fluency/);
  assert.match(populatedHtml, /Pending/);
});

test("DashboardPage balances left analysis column with PerformanceDimensionsChart alongside ReadinessSidePanel", () => {
  const dashSrc = fs.readFileSync(
    path.join(frontendRoot, "src/app/dashboard/page.tsx"),
    "utf-8"
  );
  assert.match(dashSrc, /import PerformanceDimensionsChart from/);
  assert.match(dashSrc, /lg:col-span-8 flex flex-col gap-6 min-w-0/);
  assert.match(dashSrc, /<PerformanceDimensionsChart/);
  assert.match(dashSrc, /<ReadinessSidePanel/);
});

test("MetricCards and ReadinessSidePanel distinguish Attempt Accuracy from Coding Bank Solve Rate", () => {
  const { default: MetricCards } = loadTsxModule("src/components/dashboard/MetricCards.tsx");
  const { default: ReadinessSidePanel } = loadTsxModule("src/components/dashboard/ReadinessSidePanel.tsx");

  const cardsHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(MetricCards, {
      isLoading: false,
      data: {
        atsScore: 66.3,
        resumeQualityScore: 77.1,
        codingSolved: 7,
        codingTotal: 500,
        codingAttempted: 9,
        codingSolveRate: 1.4,
        codingAccuracy: 77.8,
        interviewCount: 17,
        interviewAvgScore: 19.2,
        readinessScore: 27.1,
      },
    })
  );
  assert.match(cardsHtml, /Attempt Accuracy:\s*78%/);
  assert.match(cardsHtml, /9 attempted/);
  assert.doesNotMatch(cardsHtml, /Solve Rate:/);

  const sideHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ReadinessSidePanel, {
      score: 27.1,
      atsScore: 66.3,
      resumeQualityScore: 77.1,
      codingSolveRate: 1.4,
      codingAccuracy: 77.8,
      interviewScore: 19.2,
      isLoading: false,
    })
  );
  assert.match(sideHtml, /Coding Bank Solve Rate/);
  assert.match(sideHtml, /35% weight · 78% attempted solved/);
  assert.match(sideHtml, /1\.4%/);
});
