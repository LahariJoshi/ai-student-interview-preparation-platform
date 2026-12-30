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

const SAMPLE_CARD = {
  topic_key: "coding:dynamic-programming",
  topic_name: "Dynamic Programming",
  source_domain: "coding",
  category: "improve_weak_topics",
  category_label: "Improve Weak Topics",
  priority: "high",
  priority_score: 88.5,
  priority_factors: [
    { factor: "Accuracy Gap", impact: "+32", detail: "Accuracy is 40.0%, below 70% target." },
  ],
  accuracy_percentage: 40.0,
  average_score: 45.0,
  total_questions: 40,
  questions_attempted: 3,
  questions_solved: 1,
  correct_answers: 2,
  incorrect_answers: 3,
  total_submissions: 5,
  difficulty_level: "Easy",
  tier: "advanced",
  estimated_minutes: 105,
  estimated_duration_label: "~105 min",
  learning_status: "in_progress",
  completion_progress_pct: 40.5,
  completion_requirement: "Solve at least 3 problem(s) with >= 70% accuracy.",
  meets_completion_criteria: false,
  is_saved: false,
  is_dismissed: false,
  reason: "Your Dynamic Programming submission accuracy is 40.0% (2/5 accepted), below the 70% threshold.",
  suggested_learning_path: ["Start with 1D recurrence problems", "Practice 2D tabulation"],
  recommended_action: "Review core DP patterns and solve Easy problems.",
  recent_trend: "declining",
  prerequisites: ["Array", "Prefix Sum", "Backtracking"],
  prerequisites_met: true,
  key_concepts: ["Memoization", "Bottom-up tabulation"],
  common_pitfalls: ["Unclear state definition"],
  sample_hints: ["Define dp[i] clearly before coding transitions."],
  primary_cta_label: "Practice Dynamic Programming",
  primary_cta_href: "/coding?topic=Dynamic%20Programming",
  resources: [],
  recommended_questions: [],
};

test("LearningRecommendationsHeader renders welcome heading, level, progress, and priorities", () => {
  const { default: Header } = loadTsxModule(
    "src/components/recommendations/LearningRecommendationsHeader.tsx"
  );
  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Header, {
      header: {
        welcome_heading: "Personalized Learning Plan for Lahari",
        learning_level: "Intermediate",
        learning_level_basis: "Based on 6 solved problems and 16 interviews.",
        overall_learning_progress_pct: 34.5,
        top_priorities: ["Bit Manipulation (Improve Weak Topics)"],
        last_updated_at: "2026-12-30T04:30:00Z",
        coding_accuracy: 66.7,
        interview_avg_score: 52.0,
        readiness_score: 48.2,
      },
      onRefresh: () => {},
    })
  );

  assert.match(html, /Personalized Learning Plan for Lahari/);
  assert.match(html, /Current Level: Intermediate/);
  assert.match(html, /34\.5%/);
  assert.match(html, /Bit Manipulation/);
});

test("RecommendationSummaryCards renders all 7 real database KPI cards", () => {
  const { default: SummaryCards } = loadTsxModule(
    "src/components/recommendations/RecommendationSummaryCards.tsx"
  );
  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(SummaryCards, {
      summary: {
        total_recommended_topics: 24,
        high_priority_topics: 8,
        medium_priority_topics: 10,
        low_priority_topics: 6,
        topics_completed: 3,
        topics_in_progress: 5,
        topics_requiring_improvement: 4,
        recommended_practice_questions: 18,
        saved_recommendations_count: 2,
        dismissed_recommendations_count: 1,
        total_topics_tracked: 28,
        learning_progress_percentage: 29.4,
      },
    })
  );

  assert.match(html, /24/);
  assert.match(html, /8/);
  assert.match(html, /29\.4%/);
  assert.match(html, /18/);
  assert.doesNotMatch(html, /NaN/);
});

test("RecommendationCard renders explainable reason, metrics, and all functional buttons", () => {
  const { default: RecommendationCard } = loadTsxModule(
    "src/components/recommendations/RecommendationCard.tsx"
  );
  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(RecommendationCard, {
      item: SAMPLE_CARD,
      onStartLearning: () => {},
      onMarkCompleted: () => {},
      onToggleSave: () => {},
      onToggleDismiss: () => {},
      onViewDetails: () => {},
    })
  );

  assert.match(html, /Dynamic Programming/);
  assert.match(html, /high priority/i);
  assert.match(html, /40\.0%/);
  assert.match(html, /~105 min/);
  assert.match(html, /Continue Learning|Start Learning/);
  assert.match(html, /Practice Questions/);
  assert.match(html, /Topic Details/);
  assert.match(html, /Mark Completed/);
  assert.doesNotMatch(html, /NaN%/);
});

test("RecommendationFilterBar renders search, dropdowns, sort, and all 7 categories", () => {
  const { default: FilterBar } = loadTsxModule(
    "src/components/recommendations/RecommendationFilterBar.tsx"
  );
  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(FilterBar, {
      search: "dp",
      priority: "all",
      difficulty: "all",
      status: "all",
      category: "all",
      sortBy: "priority",
      totalResults: 12,
      onSearchChange: () => {},
      onPriorityChange: () => {},
      onDifficultyChange: () => {},
      onStatusChange: () => {},
      onCategoryChange: () => {},
      onSortByChange: () => {},
      onClearFilters: () => {},
    })
  );

  assert.match(html, /Improve Weak Topics/);
  assert.match(html, /Strengthen Skills/);
  assert.match(html, /Learn New Topics/);
  assert.match(html, /Interview Prep/);
  assert.match(html, /Revision/);
  assert.match(html, /Advanced Learning/);
  assert.match(html, /Clear All Filters/);
});

test("LearningRoadmap renders Beginner, Intermediate, and Advanced tiers with prerequisite status", () => {
  const { default: Roadmap } = loadTsxModule(
    "src/components/recommendations/LearningRoadmap.tsx"
  );
  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Roadmap, {
      nodes: [
        {
          topic_key: "coding:array",
          topic_name: "Array",
          order: 1,
          tier: "beginner",
          prerequisites: [],
          prerequisites_met: true,
          unmet_prerequisites: [],
          roadmap_state: "completed",
          learning_status: "completed",
          accuracy_percentage: 100.0,
          average_score: 100.0,
          questions_attempted: 3,
          questions_solved: 3,
          total_questions: 14,
          completion_progress_pct: 100.0,
          description: "Array foundations",
          recommended_next_step: "Explore harder arrays",
          practice_href: "/coding?topic=Array",
        },
        {
          topic_key: "coding:dynamic-programming",
          topic_name: "Dynamic Programming",
          order: 22,
          tier: "advanced",
          prerequisites: ["Array", "Backtracking"],
          prerequisites_met: false,
          unmet_prerequisites: ["Backtracking"],
          roadmap_state: "locked",
          learning_status: "not_started",
          accuracy_percentage: null,
          average_score: null,
          questions_attempted: 0,
          questions_solved: 0,
          total_questions: 40,
          completion_progress_pct: 0.0,
          description: "Optimal substructure & DP",
          recommended_next_step: "Complete Backtracking first",
          practice_href: "/coding?topic=Dynamic%20Programming",
        },
      ],
    })
  );

  assert.match(html, /Stage 1 · Beginner Foundations/);
  assert.match(html, /Stage 2 · Intermediate Data Structures/);
  assert.match(html, /Stage 3 · Advanced Mastery/);
  assert.match(html, /Complete first: Backtracking/);
});

test("TopicRecommendationList, RecommendedPracticeSection, LearningInsights, LearningProgressTracker, SavedRecommendations, and TopicDetailModal render cleanly", () => {
  const { default: TopicList } = loadTsxModule(
    "src/components/recommendations/TopicRecommendationList.tsx"
  );
  const { default: PracticeSec } = loadTsxModule(
    "src/components/recommendations/RecommendedPracticeSection.tsx"
  );
  const { default: Insights } = loadTsxModule(
    "src/components/recommendations/LearningInsights.tsx"
  );
  const { default: ProgressTracker } = loadTsxModule(
    "src/components/recommendations/LearningProgressTracker.tsx"
  );
  const { default: SavedQueue } = loadTsxModule(
    "src/components/recommendations/SavedRecommendations.tsx"
  );
  const { default: Modal } = loadTsxModule(
    "src/components/recommendations/TopicDetailModal.tsx"
  );

  const topicHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(TopicList, {
      topics: [
        {
          topic_key: "coding:bit-manipulation",
          topic_name: "Bit Manipulation",
          source_domain: "coding",
          tier: "beginner",
          total_questions: 21,
          questions_attempted: 1,
          questions_solved: 0,
          total_attempts: 3,
          correct_answers: 0,
          incorrect_answers: 3,
          accuracy_percentage: 0.0,
          average_score: 83.3,
          proficiency_level: "Needs Practice",
          strength_status: "weak",
          learning_status: "in_progress",
          priority: "high",
          priority_score: 90.0,
          recommended_category: "improve_weak_topics",
          recommended_next_step: "Retry failed bit problems",
          is_saved: false,
          is_dismissed: false,
          completion_progress_pct: 0.0,
          meets_completion_criteria: false,
          practice_href: "/coding?topic=Bit%20Manipulation",
        },
      ],
    })
  );
  assert.match(topicHtml, /Bit Manipulation/);
  assert.match(topicHtml, /0\.0%/);

  const pracHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(PracticeSec, {
      questions: [
        {
          question_id: "q-1",
          title: "Codeforces 555A",
          slug: "cf-555a",
          topic: "Bit Manipulation",
          difficulty: "Hard",
          recommendation_mode: "retry",
          reason: "Retry failed test cases",
          is_solved: false,
          attempts_count: 3,
          hints_count: 2,
          href: "/coding/q-1",
        },
      ],
      activeMode: "recommended",
      selectedTopic: "all",
      selectedDifficulty: "all",
      availableTopics: ["Bit Manipulation"],
      onModeChange: () => {},
      onTopicChange: () => {},
      onDifficultyChange: () => {},
    })
  );
  assert.match(pracHtml, /Codeforces 555A/);
  assert.match(pracHtml, /Start Recommended Practice/);

  const insHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Insights, {
      insights: {
        has_sufficient_data: true,
        strongest_area: "Array",
        weakest_area: "Bit Manipulation",
        topics_requiring_revision: ["Matrix"],
        improving_topics: ["Backtracking"],
        declining_topics: [],
        suggested_priorities: ["Bit Manipulation"],
        recommended_next_activity: "Retry Bit Manipulation",
        recommended_next_href: "/coding?topic=Bit%20Manipulation",
        ai_coach_summary: "Focus on Bit Manipulation while maintaining Array mastery.",
        ai_coach_source: "deterministic",
        items: [],
      },
    })
  );
  assert.match(insHtml, /Strongest Area/);
  assert.match(insHtml, /Bit Manipulation/);

  const progHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(ProgressTracker, {
      milestones: [
        {
          milestone_key: "first_topic_started",
          title: "First Topic Explored",
          description: "Start your first topic",
          category: "exploration",
          earned: true,
          progress_text: "1/1 topic",
        },
      ],
      recentHistory: [],
      overallProgressPct: 12.0,
      topicsCompleted: 1,
      topicsInProgress: 5,
      totalTracked: 22,
    })
  );
  assert.match(progHtml, /First Topic Explored/);

  const savedHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(SavedQueue, {
      savedItems: [SAMPLE_CARD],
      dismissedItems: [],
      onToggleSave: () => {},
      onToggleDismiss: () => {},
      onViewDetails: () => {},
    })
  );
  assert.match(savedHtml, /Saved \(1\)/);

  const modalHtml = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Modal, {
      topic: SAMPLE_CARD,
      onClose: () => {},
      onStartLearning: () => {},
      onMarkCompleted: () => {},
    })
  );
  assert.match(modalHtml, /Completion Criteria:/);
  assert.match(modalHtml, /Pattern Hints from Question Bank/);
});
