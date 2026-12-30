"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Map,
  CheckCircle2,
  Lock,
  PlayCircle,
  Unlock,
  ArrowRight,
  ChevronRight,
} from "lucide-react";
import { RoadmapNode } from "@/types/recommendations";

interface LearningRoadmapProps {
  nodes: RoadmapNode[];
  isLoading?: boolean;
  onSelectTopic?: (topicKey: string) => void;
}

export default function LearningRoadmap({
  nodes,
  isLoading = false,
  onSelectTopic,
}: LearningRoadmapProps) {
  const [activeTier, setActiveTier] = useState<"all" | "beginner" | "intermediate" | "advanced">("all");

  if (isLoading && nodes.length === 0) {
    return (
      <div className="bg-white dark:bg-[#111F31] rounded-2xl p-6 border border-[#E5E9EF] dark:border-[#1E324B] h-64 animate-pulse" />
    );
  }

  const tiers: Array<{ key: "beginner" | "intermediate" | "advanced"; label: string; subtitle: string }> = [
    { key: "beginner", label: "Stage 1 · Beginner Foundations", subtitle: "Core sequences, hashing, two pointers & bit fundamentals" },
    { key: "intermediate", label: "Stage 2 · Intermediate Data Structures", subtitle: "Linear structures, binary search, trees, greedy & intervals" },
    { key: "advanced", label: "Stage 3 · Advanced Mastery", subtitle: "Heaps, tries, backtracking, graphs & dynamic programming" },
  ];

  const visibleTiers = activeTier === "all" ? tiers : tiers.filter((t) => t.key === activeTier);

  const stateBadge = (state: string) => {
    switch (state) {
      case "completed":
        return {
          label: "Completed",
          icon: CheckCircle2,
          pill: "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30",
          ring: "border-emerald-300 dark:border-emerald-500/40",
        };
      case "current":
        return {
          label: "In Progress",
          icon: PlayCircle,
          pill: "bg-[#FFF6E8] dark:bg-amber-500/15 text-[#B45309] dark:text-amber-300 border-amber-200 dark:border-amber-500/30",
          ring: "border-[#F5A623]/60",
        };
      case "unlocked":
        return {
          label: "Ready Next",
          icon: Unlock,
          pill: "bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 border-[#BCD3E6] dark:border-sky-500/30",
          ring: "border-[#BCD3E6] dark:border-[#1E324B]",
        };
      default:
        return {
          label: "Prerequisites Needed",
          icon: Lock,
          pill: "bg-slate-100 dark:bg-slate-800 text-[#8993A0] dark:text-slate-400 border-slate-200 dark:border-slate-700",
          ring: "border-[#E5E9EF] dark:border-[#1E324B] opacity-85",
        };
    }
  };

  return (
    <section
      aria-label="Learning Roadmap"
      className="bg-white dark:bg-[#111F31] rounded-2xl p-5 sm:p-6 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] space-y-5"
    >
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#F0F5FA] dark:bg-sky-500/15 text-[#123E63] dark:text-sky-300 flex items-center justify-center">
            <Map className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base sm:text-lg font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
              Personalized Learning Roadmap
            </h3>
            <p className="text-xs text-[#8993A0] dark:text-slate-400">
              Prerequisite-aware progression across the 22-topic coding curriculum
            </p>
          </div>
        </div>

        <div className="flex flex-wrap sm:flex-nowrap items-center gap-1 bg-[#F1F3F6] dark:bg-[#0B1522] p-1 rounded-xl border border-[#E5E9EF] dark:border-[#1E324B] self-start md:self-auto shrink-0">
          {(
            [
              { val: "all", label: "All Stages" },
              { val: "beginner", label: "Beginner" },
              { val: "intermediate", label: "Intermediate" },
              { val: "advanced", label: "Advanced" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.val}
              type="button"
              onClick={() => setActiveTier(tab.val)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-bold whitespace-nowrap transition ${
                activeTier === tab.val
                  ? "bg-[#123E63] text-white shadow-xs"
                  : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-white"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-6">
        {visibleTiers.map((tier) => {
          const tierNodes = nodes.filter((n) => n.tier === tier.key);
          const completedInTier = tierNodes.filter((n) => n.roadmap_state === "completed").length;

          return (
            <div key={tier.key} className="space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 pb-2 border-b border-[#E5E9EF] dark:border-[#1E324B]">
                <div>
                  <h4 className="text-sm font-extrabold text-[#123E63] dark:text-sky-300">
                    {tier.label}
                  </h4>
                  <p className="text-[11px] text-[#8993A0] dark:text-slate-400">{tier.subtitle}</p>
                </div>
                <span className="text-xs font-bold text-[#202B38] dark:text-slate-200">
                  {completedInTier}/{tierNodes.length} completed
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3.5">
                {tierNodes.map((node) => {
                  const style = stateBadge(node.roadmap_state);
                  const StateIcon = style.icon;
                  return (
                    <div
                      key={node.topic_key}
                      className={`p-4 rounded-xl bg-[#F8F9FA] dark:bg-[#0B1522] border ${style.ring} flex flex-col justify-between gap-3 transition hover:shadow-sm`}
                    >
                      <div className="space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[10px] font-bold text-[#8993A0] dark:text-slate-400">
                            #{node.order}
                          </span>
                          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border ${style.pill}`}>
                            <StateIcon className="w-3 h-3" />
                            <span>{style.label}</span>
                          </span>
                        </div>

                        <h5 className="text-sm font-extrabold text-[#202B38] dark:text-slate-100">
                          {node.topic_name}
                        </h5>

                        <p className="text-[11px] text-[#8993A0] dark:text-slate-400 line-clamp-2">
                          {node.description}
                        </p>

                        {node.prerequisites.length > 0 && (
                          <div className="text-[10px] text-[#8993A0] dark:text-slate-400">
                            <span className="font-semibold text-[#202B38] dark:text-slate-300">Prerequisites: </span>
                            {node.prerequisites.join(", ")}
                          </div>
                        )}

                        {node.unmet_prerequisites.length > 0 && (
                          <div className="text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                            Complete first: {node.unmet_prerequisites.join(", ")}
                          </div>
                        )}
                      </div>

                      <div className="space-y-2 pt-2 border-t border-[#E5E9EF] dark:border-[#1E324B]">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-[#8993A0] dark:text-slate-400">
                            Solved: <strong className="text-[#202B38] dark:text-slate-100">{node.questions_solved}/{node.total_questions}</strong>
                          </span>
                          <span className="font-bold text-[#123E63] dark:text-sky-300">
                            {node.accuracy_percentage !== null ? `${node.accuracy_percentage.toFixed(0)}% acc` : "Not started"}
                          </span>
                        </div>

                        <div className="flex items-center justify-between gap-2">
                          {onSelectTopic && (
                            <button
                              type="button"
                              onClick={() => onSelectTopic(node.topic_key)}
                              className="text-[11px] font-bold text-[#123E63] dark:text-sky-300 hover:underline inline-flex items-center gap-0.5"
                            >
                              <span>Resources</span>
                              <ChevronRight className="w-3 h-3" />
                            </button>
                          )}

                          <Link
                            href={node.practice_href}
                            className="text-[11px] font-bold text-[#F5A623] hover:underline inline-flex items-center gap-1 ml-auto"
                          >
                            <span>Practice</span>
                            <ArrowRight className="w-3 h-3" />
                          </Link>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
