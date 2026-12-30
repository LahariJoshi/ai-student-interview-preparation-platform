"use client";

import React, { useState, useEffect, useCallback, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { apiFetch, ApiError } from "@/lib/api";
import {
  RecommendationOverviewResponse,
  RecommendationCardData,
  PracticeQuestionRec,
  PracticeRecommendationsResponse,
  RecommendationActionResponse,
} from "@/types/recommendations";
import LearningRecommendationsHeader from "@/components/recommendations/LearningRecommendationsHeader";
import RecommendationSummaryCards from "@/components/recommendations/RecommendationSummaryCards";
import LearningInsights from "@/components/recommendations/LearningInsights";
import RecommendationFilterBar from "@/components/recommendations/RecommendationFilterBar";
import PersonalizedRecommendations from "@/components/recommendations/PersonalizedRecommendations";
import LearningRoadmap from "@/components/recommendations/LearningRoadmap";
import RecommendedPracticeSection from "@/components/recommendations/RecommendedPracticeSection";
import TopicRecommendationList from "@/components/recommendations/TopicRecommendationList";
import LearningProgressTracker from "@/components/recommendations/LearningProgressTracker";
import SavedRecommendations from "@/components/recommendations/SavedRecommendations";
import TopicDetailModal from "@/components/recommendations/TopicDetailModal";
import { AlertCircle, RefreshCw, CheckCircle2, X } from "lucide-react";

export default function RecommendationsPage() {
  const router = useRouter();
  const { user, isLoading: authLoading, checkAuth } = useAuth();

  useEffect(() => {
    if (!authLoading && !user) {
      router.push("/login");
    }
  }, [user, authLoading, router]);

  // Filter & pagination state
  const [search, setSearch] = useState("");
  const [priority, setPriority] = useState("all");
  const [difficulty, setDifficulty] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [category, setCategory] = useState("all");
  const [sortBy, setSortBy] = useState("priority");
  const [page, setPage] = useState(1);

  // Practice section filter state
  const [practiceMode, setPracticeMode] = useState("recommended");
  const [practiceTopic, setPracticeTopic] = useState("all");
  const [practiceDifficulty, setPracticeDifficulty] = useState("all");
  const [practiceQuestions, setPracticeQuestions] = useState<PracticeQuestionRec[]>([]);
  const [practiceLoading, setPracticeLoading] = useState(false);

  // Overview state
  const [overview, setOverview] = useState<RecommendationOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Action feedback & modal state
  const [busyTopicKey, setBusyTopicKey] = useState<string | null>(null);
  const [feedbackBanner, setFeedbackBanner] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [selectedTopicDetail, setSelectedTopicDetail] =
    useState<RecommendationCardData | null>(null);

  const fetchRecommendations = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      params.set("priority", priority);
      params.set("difficulty", difficulty);
      params.set("status", statusFilter);
      params.set("category", category);
      params.set("sort_by", sortBy);
      params.set("page", String(page));
      params.set("limit", "12");

      const data = await apiFetch<RecommendationOverviewResponse>(
        `/recommendations?${params.toString()}`
      );
      setOverview(data);

      // Keep practice list synchronized when in default recommended view
      if (
        practiceMode === "recommended" &&
        practiceTopic === "all" &&
        practiceDifficulty === "all"
      ) {
        setPracticeQuestions(data.practice_recommendations || []);
      }
    } catch (e: unknown) {
      if (e instanceof ApiError && e.status === 401) {
        await checkAuth();
        router.push("/login");
        return;
      }
      setErrorMsg(
        e instanceof Error
          ? e.message
          : "Unable to load personalized learning recommendations."
      );
    } finally {
      setLoading(false);
    }
  }, [
    user,
    search,
    priority,
    difficulty,
    statusFilter,
    category,
    sortBy,
    page,
    practiceMode,
    practiceTopic,
    practiceDifficulty,
    checkAuth,
    router,
  ]);

  const fetchPracticeQuestions = useCallback(async () => {
    if (!user) return;
    setPracticeLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("mode", practiceMode);
      if (practiceTopic !== "all") params.set("topic", practiceTopic);
      if (practiceDifficulty !== "all") params.set("difficulty", practiceDifficulty);
      params.set("limit", "12");
      const res = await apiFetch<PracticeRecommendationsResponse>(
        `/recommendations/practice?${params.toString()}`
      );
      setPracticeQuestions(res.questions || []);
    } catch (e: unknown) {
      if (e instanceof ApiError && e.status === 401) {
        await checkAuth();
        router.push("/login");
        return;
      }
      console.error("Failed to fetch practice questions:", e);
    } finally {
      setPracticeLoading(false);
    }
  }, [user, practiceMode, practiceTopic, practiceDifficulty, checkAuth, router]);

  useEffect(() => {
    if (user) {
      fetchRecommendations();
    } else if (!authLoading) {
      setLoading(false);
    }
  }, [user, authLoading, fetchRecommendations]);

  useEffect(() => {
    if (!user) return;
    if (
      practiceMode !== "recommended" ||
      practiceTopic !== "all" ||
      practiceDifficulty !== "all"
    ) {
      fetchPracticeQuestions();
    }
  }, [user, practiceMode, practiceTopic, practiceDifficulty, fetchPracticeQuestions]);

  const handleClearFilters = () => {
    setSearch("");
    setPriority("all");
    setDifficulty("all");
    setStatusFilter("all");
    setCategory("all");
    setSortBy("priority");
    setPage(1);
  };

  const handleStatusUpdate = async (
    topicKey: string,
    nextStatus: "in_progress" | "completed" | "not_started"
  ) => {
    setBusyTopicKey(topicKey);
    setFeedbackBanner(null);
    try {
      const res = await apiFetch<RecommendationActionResponse>(
        `/recommendations/topics/${encodeURIComponent(topicKey)}/status`,
        {
          method: "POST",
          body: JSON.stringify({ status: nextStatus }),
        }
      );
      setFeedbackBanner({ type: "success", text: res.message });
      setSelectedTopicDetail(null);
      await fetchRecommendations();
    } catch (e: unknown) {
      setFeedbackBanner({
        type: "error",
        text: e instanceof Error ? e.message : "Could not update topic status.",
      });
    } finally {
      setBusyTopicKey(null);
    }
  };

  const handleToggleSave = async (topicKey: string, nextSaved: boolean) => {
    setBusyTopicKey(topicKey);
    setFeedbackBanner(null);
    try {
      const res = await apiFetch<RecommendationActionResponse>(
        `/recommendations/topics/${encodeURIComponent(topicKey)}/save`,
        {
          method: "POST",
          body: JSON.stringify({ saved: nextSaved }),
        }
      );
      setFeedbackBanner({ type: "success", text: res.message });
      await fetchRecommendations();
    } catch (e: unknown) {
      setFeedbackBanner({
        type: "error",
        text: e instanceof Error ? e.message : "Could not update saved state.",
      });
    } finally {
      setBusyTopicKey(null);
    }
  };

  const handleToggleDismiss = async (topicKey: string, nextDismissed: boolean) => {
    setBusyTopicKey(topicKey);
    setFeedbackBanner(null);
    try {
      const res = await apiFetch<RecommendationActionResponse>(
        `/recommendations/topics/${encodeURIComponent(topicKey)}/dismiss`,
        {
          method: "POST",
          body: JSON.stringify({ dismissed: nextDismissed }),
        }
      );
      setFeedbackBanner({ type: "success", text: res.message });
      await fetchRecommendations();
    } catch (e: unknown) {
      setFeedbackBanner({
        type: "error",
        text: e instanceof Error ? e.message : "Could not update dismissed state.",
      });
    } finally {
      setBusyTopicKey(null);
    }
  };

  const handleOpenTopicFromRoadmap = (topicKey: string) => {
    const allCards = [
      ...(overview?.recommendations || []),
      ...(overview?.saved_recommendations || []),
      ...(overview?.dismissed_recommendations || []),
    ];
    const match = allCards.find((c) => c.topic_key === topicKey);
    if (match) {
      setSelectedTopicDetail(match);
      return;
    }
    const node = (overview?.roadmap || []).find((n) => n.topic_key === topicKey);
    const row = (overview?.topic_recommendations || []).find((r) => r.topic_key === topicKey);
    if (node) {
      setSelectedTopicDetail({
        topic_key: node.topic_key,
        topic_name: node.topic_name,
        source_domain: "coding",
        category: row?.recommended_category || "learn_new_topics",
        category_label: node.roadmap_state === "locked" ? "Prerequisites Needed" : "Roadmap Topic",
        priority: node.priority || row?.priority || "medium",
        priority_score: row?.priority_score ?? 50,
        priority_factors: [],
        accuracy_percentage: node.accuracy_percentage,
        average_score: node.average_score,
        total_questions: node.total_questions,
        questions_attempted: node.questions_attempted,
        questions_solved: node.questions_solved,
        correct_answers: row?.correct_answers ?? 0,
        incorrect_answers: row?.incorrect_answers ?? 0,
        total_submissions: row?.total_attempts ?? 0,
        difficulty_level: node.tier === "beginner" ? "Easy" : "Medium",
        tier: node.tier,
        estimated_minutes: null,
        estimated_duration_label: null,
        learning_status: node.learning_status,
        completion_progress_pct: node.completion_progress_pct,
        completion_requirement: `Solve at least ${Math.min(3, Math.max(1, node.total_questions))} problem(s) with >= 70% accuracy and >= 75% avg score.`,
        meets_completion_criteria: row?.meets_completion_criteria ?? false,
        is_saved: row?.is_saved ?? false,
        is_dismissed: row?.is_dismissed ?? false,
        reason: node.unmet_prerequisites.length > 0
          ? `${node.description} Complete prerequisites first: ${node.unmet_prerequisites.join(", ")}.`
          : node.description,
        suggested_learning_path: [node.recommended_next_step],
        recommended_action: node.recommended_next_step,
        recent_trend: "insufficient_data",
        prerequisites: node.prerequisites,
        prerequisites_met: node.prerequisites_met,
        key_concepts: [],
        common_pitfalls: [],
        sample_hints: [],
        primary_cta_label: `Practice ${node.topic_name}`,
        primary_cta_href: node.practice_href,
        resources: [],
        recommended_questions: [],
      });
    }
  };

  const codingTopicsList = useMemo(() => {
    return (overview?.topic_recommendations || [])
      .filter((t) => t.source_domain === "coding")
      .map((t) => t.topic_name);
  }, [overview]);

  const isBusy = loading || authLoading;

  return (
    <div className="space-y-6">
      {/* 1. Personalized Header */}
      <LearningRecommendationsHeader
        header={overview?.header}
        isLoading={isBusy}
        onRefresh={fetchRecommendations}
      />

      {/* Action Feedback Toast/Banner */}
      {feedbackBanner && (
        <div
          role="status"
          className={`p-3.5 rounded-2xl border text-xs font-semibold flex items-center justify-between gap-3 ${
            feedbackBanner.type === "success"
              ? "bg-emerald-50 dark:bg-emerald-500/15 border-emerald-200 dark:border-emerald-500/30 text-emerald-800 dark:text-emerald-200"
              : "bg-rose-50 dark:bg-rose-500/15 border-rose-200 dark:border-rose-500/30 text-rose-800 dark:text-rose-200"
          }`}
        >
          <div className="flex items-center gap-2">
            {feedbackBanner.type === "success" ? (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0" />
            )}
            <span>{feedbackBanner.text}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedbackBanner(null)}
            aria-label="Dismiss notification"
            className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/10"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Error Alert with Retry */}
      {errorMsg && (
        <div
          role="alert"
          className="p-4 rounded-2xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-rose-700 dark:text-rose-200 text-xs font-medium flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={fetchRecommendations}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition self-start sm:self-auto"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* 2. Summary KPI Cards */}
      <RecommendationSummaryCards summary={overview?.summary} isLoading={isBusy} />

      {/* 3. AI-Powered Learning Insights */}
      <LearningInsights insights={overview?.insights} isLoading={isBusy} />

      {/* 4. Filter, Search & Sort Bar */}
      <RecommendationFilterBar
        search={search}
        priority={priority}
        difficulty={difficulty}
        status={statusFilter}
        category={category}
        sortBy={sortBy}
        totalResults={overview?.total_recommendations ?? 0}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        onPriorityChange={(val) => {
          setPriority(val);
          setPage(1);
        }}
        onDifficultyChange={(val) => {
          setDifficulty(val);
          setPage(1);
        }}
        onStatusChange={(val) => {
          setStatusFilter(val);
          setPage(1);
        }}
        onCategoryChange={(val) => {
          setCategory(val);
          setPage(1);
        }}
        onSortByChange={(val) => {
          setSortBy(val);
          setPage(1);
        }}
        onClearFilters={handleClearFilters}
      />

      {/* 5. Personalized Recommendation Cards */}
      <PersonalizedRecommendations
        recommendations={overview?.recommendations || []}
        totalCount={overview?.total_recommendations ?? 0}
        page={overview?.page ?? 1}
        totalPages={overview?.total_pages ?? 1}
        isLoading={isBusy}
        busyTopicKey={busyTopicKey}
        onPageChange={setPage}
        onClearFilters={handleClearFilters}
        onStartLearning={(tk) => handleStatusUpdate(tk, "in_progress")}
        onMarkCompleted={(tk) => handleStatusUpdate(tk, "completed")}
        onToggleSave={handleToggleSave}
        onToggleDismiss={handleToggleDismiss}
        onViewDetails={(item) => setSelectedTopicDetail(item)}
      />

      {/* 6. Recommended Practice Questions */}
      <RecommendedPracticeSection
        questions={practiceQuestions}
        activeMode={practiceMode}
        selectedTopic={practiceTopic}
        selectedDifficulty={practiceDifficulty}
        availableTopics={codingTopicsList}
        isLoading={isBusy || practiceLoading}
        onModeChange={(m) => setPracticeMode(m)}
        onTopicChange={(t) => setPracticeTopic(t)}
        onDifficultyChange={(d) => setPracticeDifficulty(d)}
      />

      {/* 7. Prerequisite-Aware Learning Roadmap */}
      <LearningRoadmap
        nodes={overview?.roadmap || []}
        isLoading={isBusy}
        onSelectTopic={handleOpenTopicFromRoadmap}
      />

      {/* 8. Topic-Wise Learning Analysis */}
      <TopicRecommendationList
        topics={overview?.topic_recommendations || []}
        isLoading={isBusy}
      />

      {/* 9. Learning Progress & Milestones */}
      <LearningProgressTracker
        milestones={overview?.milestones || []}
        recentHistory={overview?.recent_history || []}
        overallProgressPct={overview?.summary.learning_progress_percentage ?? 0}
        topicsCompleted={overview?.summary.topics_completed ?? 0}
        topicsInProgress={overview?.summary.topics_in_progress ?? 0}
        totalTracked={overview?.summary.total_topics_tracked ?? 0}
      />

      {/* 10. Saved & Dismissed Queue */}
      <SavedRecommendations
        savedItems={overview?.saved_recommendations || []}
        dismissedItems={overview?.dismissed_recommendations || []}
        busyTopicKey={busyTopicKey}
        onToggleSave={handleToggleSave}
        onToggleDismiss={handleToggleDismiss}
        onViewDetails={(item) => setSelectedTopicDetail(item)}
      />

      {/* 11. Topic Detail Modal */}
      <TopicDetailModal
        topic={selectedTopicDetail}
        onClose={() => setSelectedTopicDetail(null)}
        onStartLearning={(tk) => handleStatusUpdate(tk, "in_progress")}
        onMarkCompleted={(tk) => handleStatusUpdate(tk, "completed")}
      />
    </div>
  );
}
