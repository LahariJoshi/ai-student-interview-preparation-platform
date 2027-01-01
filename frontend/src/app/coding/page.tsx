"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import QuestionList from "@/components/coding/QuestionList";
import CodingProgress from "@/components/coding/CodingProgress";
import { Code2, BarChart2, BookOpen } from "lucide-react";

function CodingPageContent() {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [activeTab, setActiveTab] = useState<"problems" | "progress">("problems");

  const topicParam = searchParams.get("topic");
  const difficultyParam = searchParams.get("difficulty");
  const searchParam = searchParams.get("search");
  const statusParam = searchParams.get("status");

  useEffect(() => {
    if (topicParam || difficultyParam || searchParam || statusParam) {
      setActiveTab("problems");
    }
  }, [topicParam, difficultyParam, searchParam, statusParam]);

  useEffect(() => {
    if (!isLoading && !user) {
      router.push("/login");
    }
  }, [user, isLoading, router]);

  if (isLoading) {
    return (
      <div className="py-20 text-center text-[#8993A0]">
        <div className="animate-spin w-8 h-8 border-2 border-[#123E63] border-t-transparent rounded-full mx-auto mb-4" />
        <p className="text-xs font-semibold">Loading coding sandbox...</p>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="bg-white dark:bg-[#111F31] rounded-2xl p-6 sm:p-7 shadow-card border border-[#E5E9EF] dark:border-[#1E324B] flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#123E63]/10 dark:bg-[#1E324B] border border-[#123E63]/20 dark:border-[#2C4768] text-[#123E63] dark:text-[#BCD3E6] text-xs font-semibold mb-2">
            <Code2 className="w-3.5 h-3.5 text-[#F5A623]" />
            Algorithmic Problem Sandbox
          </div>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[#202B38] dark:text-slate-100 tracking-tight">
            Technical Coding Practice
          </h2>
          <p className="text-xs sm:text-sm text-[#8993A0] dark:text-slate-400 mt-1">
            Solve algorithmic problems in Python, JavaScript, TypeScript, Java, or C++ with automated sample &amp; hidden tests, runtime/memory metrics, and topic analytics.
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="flex items-center p-1 bg-[#F1F3F6] dark:bg-[#0D1A2B] border border-[#E5E9EF] dark:border-[#1E324B] rounded-xl self-start md:self-auto shrink-0">
          <button
            onClick={() => setActiveTab("problems")}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold transition ${
              activeTab === "problems"
                ? "bg-[#123E63] text-white shadow-xs"
                : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-slate-200"
            }`}
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>Problem Bank</span>
          </button>
          <button
            onClick={() => setActiveTab("progress")}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold transition ${
              activeTab === "progress"
                ? "bg-[#123E63] text-white shadow-xs"
                : "text-[#8993A0] dark:text-slate-400 hover:text-[#202B38] dark:hover:text-slate-200"
            }`}
          >
            <BarChart2 className="w-3.5 h-3.5" />
            <span>My Progress & Analytics</span>
          </button>
        </div>
      </div>

      {/* Main Tab Content */}
      {activeTab === "problems" ? (
        <QuestionList />
      ) : (
        <CodingProgress />
      )}
    </div>
  );
}

export default function CodingPage() {
  return (
    <Suspense
      fallback={
        <div className="py-16 text-center text-[#8993A0] text-xs font-semibold">
          Loading coding sandbox...
        </div>
      }
    >
      <CodingPageContent />
    </Suspense>
  );
}
