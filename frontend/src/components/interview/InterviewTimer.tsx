"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { Clock, AlertTriangle } from "lucide-react";

interface InterviewTimerProps {
  totalMinutes: number;
  sessionId?: string;
  expiresAt?: string | null;
  serverTime?: string | null;
  onTimeExpired?: () => void;
}

export default function InterviewTimer({
  totalMinutes,
  sessionId,
  expiresAt,
  serverTime,
  onTimeExpired,
}: InterviewTimerProps) {
  const storageKey = sessionId ? `interview_timer_${sessionId}` : null;
  const expiredFiredRef = useRef(false);
  const onTimeExpiredRef = useRef(onTimeExpired);
  onTimeExpiredRef.current = onTimeExpired;

  // Compute server-to-client clock skew offset once per serverTime update
  const clockOffsetRef = useRef<number>(0);
  const deadlineMsRef = useRef<number>(0);

  const resolveDeadlineMs = useCallback((): number => {
    if (serverTime) {
      const serverMs = Date.parse(serverTime);
      if (!Number.isNaN(serverMs)) {
        clockOffsetRef.current = serverMs - Date.now();
      }
    }

    if (expiresAt) {
      const parsed = Date.parse(expiresAt);
      if (!Number.isNaN(parsed)) {
        if (storageKey && typeof window !== "undefined") {
          try {
            window.localStorage.setItem(storageKey, expiresAt);
          } catch {}
        }
        return parsed;
      }
    }

    // Fallback to persisted deadline across refresh/navigation
    if (storageKey && typeof window !== "undefined") {
      try {
        const stored = window.localStorage.getItem(storageKey);
        if (stored) {
          const parsedStored = Date.parse(stored);
          if (!Number.isNaN(parsedStored)) {
            return parsedStored;
          }
        }
      } catch {}
    }

    const fallbackDeadline = Date.now() + totalMinutes * 60 * 1000;
    if (storageKey && typeof window !== "undefined") {
      try {
        window.localStorage.setItem(storageKey, new Date(fallbackDeadline).toISOString());
      } catch {}
    }
    return fallbackDeadline;
  }, [expiresAt, serverTime, storageKey, totalMinutes]);

  const computeRemaining = useCallback((deadlineMs: number): number => {
    const adjustedNow = Date.now() + clockOffsetRef.current;
    return Math.max(0, Math.ceil((deadlineMs - adjustedNow) / 1000));
  }, []);

  const [remainingSeconds, setRemainingSeconds] = useState<number>(() => {
    if (expiresAt) {
      const serverNow = serverTime ? Date.parse(serverTime) : Date.now();
      const target = Date.parse(expiresAt);
      if (!Number.isNaN(target) && !Number.isNaN(serverNow)) {
        return Math.max(0, Math.ceil((target - serverNow) / 1000));
      }
    }
    return totalMinutes * 60;
  });

  useEffect(() => {
    deadlineMsRef.current = resolveDeadlineMs();

    const tick = () => {
      const next = computeRemaining(deadlineMsRef.current);
      setRemainingSeconds(next);
      if (next <= 0 && !expiredFiredRef.current) {
        expiredFiredRef.current = true;
        if (onTimeExpiredRef.current) {
          onTimeExpiredRef.current();
        }
      }
    };

    tick();
    const interval = setInterval(tick, 1000);

    const handleVisibilityOrFocus = () => {
      tick();
    };
    window.addEventListener("focus", handleVisibilityOrFocus);
    document.addEventListener("visibilitychange", handleVisibilityOrFocus);

    return () => {
      clearInterval(interval);
      window.removeEventListener("focus", handleVisibilityOrFocus);
      document.removeEventListener("visibilitychange", handleVisibilityOrFocus);
    };
  }, [resolveDeadlineMs, computeRemaining]);

  const mins = Math.floor(remainingSeconds / 60);
  const secs = remainingSeconds % 60;
  const isLowTime = remainingSeconds > 0 && remainingSeconds < 180; // under 3 minutes
  const isExpired = remainingSeconds === 0;

  return (
    <div
      role="timer"
      aria-live="polite"
      aria-label={`Remaining interview time: ${mins} minutes and ${secs} seconds`}
      className={`flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs font-mono font-semibold transition ${
        isExpired || isLowTime
          ? "bg-rose-50 border-rose-200 text-rose-600 animate-pulse"
          : "bg-[#F1F3F6] border-[#E5E9EF] text-[#123E63]"
      }`}
    >
      {isExpired || isLowTime ? (
        <AlertTriangle className="w-3.5 h-3.5 text-rose-500" />
      ) : (
        <Clock className="w-3.5 h-3.5 text-[#F5A623]" />
      )}
      <span>
        {isExpired ? "0:00" : `${mins}:${secs < 10 ? "0" : ""}${secs}`}
      </span>
    </div>
  );
}