"use client";

import React, { useState, useRef, useEffect, useCallback } from "react";
import { Mic, Square, Loader2, Volume2, RotateCcw, Info, AlertCircle } from "lucide-react";
import { getApiBaseUrl } from "@/lib/api";
import { AudioUploadResponse, DeliveryMetrics } from "@/types/interview";

interface PauseStats {
  pause_count: number;
  long_pause_count: number;
  total_pause_seconds: number;
  max_pause_seconds: number;
}

interface VoiceRecorderProps {
  sessionId: string;
  questionId?: string;
  onTranscriptReady: (
    transcript: string,
    metrics: DeliveryMetrics | Record<string, any>,
    duration: number,
    audioFilePath?: string | null
  ) => void;
  disabled?: boolean;
}

const SILENCE_RMS_THRESHOLD = 0.018;
const PAUSE_MIN_SECONDS = 0.9;
const LONG_PAUSE_SECONDS = 2.0;

export default function VoiceRecorder({
  sessionId,
  questionId,
  onTranscriptReady,
  disabled = false,
}: VoiceRecorderProps) {
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [recordDuration, setRecordDuration] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [liveTranscript, setLiveTranscript] = useState<string>("");
  const [interimTranscript, setInterimTranscript] = useState<string>("");
  const [isSpeechSupported, setIsSpeechSupported] = useState<boolean>(true);
  const [audioPlaybackUrl, setAudioPlaybackUrl] = useState<string | null>(null);
  const [micLevel, setMicLevel] = useState<number>(0);
  const [lastMetrics, setLastMetrics] = useState<DeliveryMetrics | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const recognitionRef = useRef<any>(null);
  const audioPlaybackUrlRef = useRef<string | null>(null);

  // Refs avoiding stale closures inside MediaRecorder.onstop & SpeechRecognition callbacks
  const isRecordingRef = useRef<boolean>(false);
  const recordingStartRef = useRef<number>(0);
  const durationRef = useRef<number>(0);
  const finalTranscriptRef = useRef<string>("");
  const interimTranscriptRef = useRef<string>("");
  const confidencesRef = useRef<number[]>([]);

  // Web Audio API silence/pause detection refs
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const analyserIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const silenceStartRef = useRef<number | null>(null);
  const hasSpokenRef = useRef<boolean>(false);
  const pauseStatsRef = useRef<PauseStats>({
    pause_count: 0,
    long_pause_count: 0,
    total_pause_seconds: 0,
    max_pause_seconds: 0,
  });

  const stopAudioMonitor = useCallback(() => {
    if (analyserIntervalRef.current) {
      clearInterval(analyserIntervalRef.current);
      analyserIntervalRef.current = null;
    }
    if (audioContextRef.current) {
      try {
        audioContextRef.current.close().catch(() => {});
      } catch {}
      audioContextRef.current = null;
    }
    analyserRef.current = null;
    setMicLevel(0);
  }, []);

  const commitActiveSilence = useCallback((nowMs: number) => {
    if (hasSpokenRef.current && silenceStartRef.current !== null) {
      const pauseSec = (nowMs - silenceStartRef.current) / 1000;
      if (pauseSec >= PAUSE_MIN_SECONDS) {
        pauseStatsRef.current.pause_count += 1;
        pauseStatsRef.current.total_pause_seconds = Number(
          (pauseStatsRef.current.total_pause_seconds + pauseSec).toFixed(2)
        );
        if (pauseSec >= LONG_PAUSE_SECONDS) {
          pauseStatsRef.current.long_pause_count += 1;
        }
        if (pauseSec > pauseStatsRef.current.max_pause_seconds) {
          pauseStatsRef.current.max_pause_seconds = Number(pauseSec.toFixed(2));
        }
      }
    }
    silenceStartRef.current = null;
  }, []);

  const createSpeechRecognition = useCallback(() => {
    if (typeof window === "undefined") return null;
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) return null;

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.lang = "en-US";

    recognition.onresult = (event: any) => {
      let sessionFinal = finalTranscriptRef.current;
      let currentInterim = "";

      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const phrase = (result?.[0]?.transcript || "").trim();
        if (!phrase) continue;
        if (result.isFinal) {
          sessionFinal = sessionFinal ? `${sessionFinal} ${phrase}` : phrase;
          const conf = result[0]?.confidence;
          if (typeof conf === "number" && conf > 0) {
            confidencesRef.current.push(conf);
          }
        } else {
          currentInterim = currentInterim ? `${currentInterim} ${phrase}` : phrase;
        }
      }

      finalTranscriptRef.current = sessionFinal;
      interimTranscriptRef.current = currentInterim;
      setLiveTranscript(sessionFinal);
      setInterimTranscript(currentInterim);
    };

    recognition.onerror = (e: any) => {
      // Keep audio recording alive on transient recognition errors
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        console.warn("Speech recognition permission warning:", e.error);
        isRecordingRef.current && setIsSpeechSupported(false);
      } else if (e.error !== "no-speech" && e.error !== "aborted") {
        console.warn("Speech recognition warning:", e.error);
      }
    };

    recognition.onend = () => {
      // Commit any trailing interim text before restarting
      if (interimTranscriptRef.current.trim()) {
        finalTranscriptRef.current = finalTranscriptRef.current
          ? `${finalTranscriptRef.current} ${interimTranscriptRef.current.trim()}`
          : interimTranscriptRef.current.trim();
        interimTranscriptRef.current = "";
        setLiveTranscript(finalTranscriptRef.current);
        setInterimTranscript("");
      }

      // Auto-restart recognition if Chrome stopped early while still recording
      if (isRecordingRef.current) {
        setTimeout(() => {
          if (isRecordingRef.current && recognitionRef.current === recognition) {
            try {
              recognition.start();
            } catch {}
          }
        }, 150);
      }
    };

    return recognition;
  }, []);

  // Initialize Web Speech API capability check & unmount cleanup
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      setIsSpeechSupported(Boolean(SpeechRecognition));
    }

    return () => {
      isRecordingRef.current = false;
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
      stopAudioMonitor();
      if (recognitionRef.current) {
        try {
          recognitionRef.current.onend = null;
          recognitionRef.current.stop();
        } catch {}
        recognitionRef.current = null;
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
        try {
          mediaRecorderRef.current.stop();
        } catch {}
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
      if (audioPlaybackUrlRef.current) {
        URL.revokeObjectURL(audioPlaybackUrlRef.current);
        audioPlaybackUrlRef.current = null;
      }
    };
  }, [stopAudioMonitor]);

  // Reset transient recording state when question or session changes
  useEffect(() => {
    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
      audioPlaybackUrlRef.current = null;
    }
    setAudioPlaybackUrl(null);
    setLiveTranscript("");
    setInterimTranscript("");
    setRecordDuration(0);
    setLastMetrics(null);
    setErrorMsg(null);
    durationRef.current = 0;
    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    confidencesRef.current = [];
  }, [sessionId, questionId]);

  const startRecording = async () => {
    setErrorMsg(null);
    setLiveTranscript("");
    setInterimTranscript("");
    setRecordDuration(0);
    setLastMetrics(null);
    audioChunksRef.current = [];
    durationRef.current = 0;
    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    confidencesRef.current = [];
    hasSpokenRef.current = false;
    silenceStartRef.current = null;
    pauseStatsRef.current = {
      pause_count: 0,
      long_pause_count: 0,
      total_pause_seconds: 0,
      max_pause_seconds: 0,
    };

    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
      audioPlaybackUrlRef.current = null;
      setAudioPlaybackUrl(null);
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;

      // Setup Web Audio API RMS analyser for real pause/silence detection
      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          const source = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 1024;
          source.connect(analyser);

          audioContextRef.current = ctx;
          analyserRef.current = analyser;
          const buffer = new Uint8Array(analyser.fftSize);

          analyserIntervalRef.current = setInterval(() => {
            if (!analyserRef.current || !isRecordingRef.current) return;
            analyserRef.current.getByteTimeDomainData(buffer);
            let sumSquares = 0;
            for (let i = 0; i < buffer.length; i++) {
              const normalized = (buffer[i] - 128) / 128;
              sumSquares += normalized * normalized;
            }
            const rms = Math.sqrt(sumSquares / buffer.length);
            setMicLevel(Math.min(100, Math.round(rms * 350)));

            const nowMs = Date.now();
            if (rms >= SILENCE_RMS_THRESHOLD) {
              if (!hasSpokenRef.current) {
                hasSpokenRef.current = true;
              } else {
                commitActiveSilence(nowMs);
              }
            } else if (hasSpokenRef.current && silenceStartRef.current === null) {
              silenceStartRef.current = nowMs;
            }
          }, 100);
        }
      } catch (audioCtxErr) {
        console.warn("Web Audio silence detection unavailable:", audioCtxErr);
      }

      // Select supported audio mime type across modern browsers
      let mimeType = "";
      if (typeof MediaRecorder !== "undefined") {
        if (MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) {
          mimeType = "audio/webm;codecs=opus";
        } else if (MediaRecorder.isTypeSupported("audio/webm")) {
          mimeType = "audio/webm";
        } else if (MediaRecorder.isTypeSupported("audio/mp4")) {
          mimeType = "audio/mp4";
        }
      }

      const options = mimeType ? { mimeType } : undefined;
      const mediaRecorder = new MediaRecorder(stream, options);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = async () => {
        const stopMs = Date.now();
        // Read real elapsed duration from refs (fixes stale closure bug!)
        const elapsedSeconds = Math.max(
          durationRef.current,
          recordingStartRef.current > 0 ? Math.round((stopMs - recordingStartRef.current) / 1000) : 0
        );
        durationRef.current = elapsedSeconds;
        setRecordDuration(elapsedSeconds);

        commitActiveSilence(stopMs);
        stopAudioMonitor();

        const chunks = [...audioChunksRef.current];
        const blobType = mediaRecorder.mimeType || "audio/webm";
        const audioBlob = new Blob(chunks, { type: blobType });

        // Release microphone hardware tracks cleanly
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;

        // Combine finalized + any trailing interim transcript
        const combinedTranscript = [
          finalTranscriptRef.current.trim(),
          interimTranscriptRef.current.trim(),
        ]
          .filter(Boolean)
          .join(" ")
          .trim();

        const avgConfidence =
          confidencesRef.current.length > 0
            ? Number(
                (
                  confidencesRef.current.reduce((a, b) => a + b, 0) /
                  confidencesRef.current.length
                ).toFixed(2)
              )
            : undefined;

        await handleRecordingFinalized(
          audioBlob,
          elapsedSeconds,
          combinedTranscript,
          { ...pauseStatsRef.current },
          avgConfidence
        );
      };

      const startTimestamp = Date.now();
      recordingStartRef.current = startTimestamp;
      isRecordingRef.current = true;
      mediaRecorder.start(250);
      setIsRecording(true);

      timerIntervalRef.current = setInterval(() => {
        const secs = Math.floor((Date.now() - startTimestamp) / 1000);
        durationRef.current = secs;
        setRecordDuration(secs);
      }, 500);

      // Start fresh SpeechRecognition instance per recording for clean state
      const recognition = createSpeechRecognition();
      if (recognition) {
        recognitionRef.current = recognition;
        try {
          recognition.start();
        } catch (recErr) {
          console.warn("Could not start speech recognition:", recErr);
        }
      }
    } catch (err: any) {
      isRecordingRef.current = false;
      stopAudioMonitor();
      const isDenied =
        err.name === "NotAllowedError" ||
        err.name === "PermissionDeniedError" ||
        err.message?.toLowerCase().includes("denied");

      setErrorMsg(
        isDenied
          ? "Microphone access was denied. Please allow microphone permissions in your browser settings to record your answer."
          : "Unable to access microphone device. Please ensure a microphone is connected and not in use by another application."
      );
      setIsRecording(false);
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
    }
  };

  const stopRecording = () => {
    isRecordingRef.current = false;
    if (timerIntervalRef.current) {
      clearInterval(timerIntervalRef.current);
      timerIntervalRef.current = null;
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.onend = null;
        recognitionRef.current.stop();
      } catch {}
    }

    if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  };

  const handleRecordingFinalized = async (
    audioBlob: Blob,
    elapsedSeconds: number,
    transcriptText: string,
    pauseStats: PauseStats,
    avgConfidence?: number
  ) => {
    if (!audioBlob || audioBlob.size < 100 || elapsedSeconds < 1) {
      setErrorMsg("Recording was too short or silent. Please speak your answer and try again.");
      audioChunksRef.current = [];
      return;
    }

    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
    }
    const newUrl = URL.createObjectURL(audioBlob);
    audioPlaybackUrlRef.current = newUrl;
    setAudioPlaybackUrl(newUrl);

    setIsProcessing(true);
    try {
      const mimeLower = (audioBlob.type || "").toLowerCase();
      let uploadFilename = "answer.webm";
      if (mimeLower.includes("mp4") || mimeLower.includes("m4a")) {
        uploadFilename = "answer.mp4";
      } else if (mimeLower.includes("ogg")) {
        uploadFilename = "answer.ogg";
      } else if (mimeLower.includes("wav")) {
        uploadFilename = "answer.wav";
      } else if (mimeLower.includes("mpeg") || mimeLower.includes("mp3")) {
        uploadFilename = "answer.mp3";
      }

      const formData = new FormData();
      formData.append("audio_file", audioBlob, uploadFilename);
      formData.append("duration_seconds", elapsedSeconds.toString());
      formData.append("transcription_text", transcriptText);
      formData.append("pause_stats_json", JSON.stringify(pauseStats));
      if (typeof avgConfidence === "number") {
        formData.append("stt_confidence", avgConfidence.toString());
      }

      const hostUrl = getApiBaseUrl();
      const res = await fetch(
        `${hostUrl}/interviews/sessions/${sessionId}/audio-upload`,
        {
          method: "POST",
          body: formData,
          credentials: "include",
        }
      );

      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || "Audio upload and analysis failed.");
      }

      const data: AudioUploadResponse = await res.json();
      setLastMetrics(data.delivery_metrics || null);
      onTranscriptReady(
        data.transcript,
        data.delivery_metrics,
        data.duration_seconds,
        data.audio_file_path
      );
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to process audio analysis.");
      if (transcriptText) {
        onTranscriptReady(transcriptText, {}, elapsedSeconds, null);
      }
    } finally {
      setIsProcessing(false);
    }
  };

  const handleReRecord = () => {
    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
      audioPlaybackUrlRef.current = null;
      setAudioPlaybackUrl(null);
    }
    audioChunksRef.current = [];
    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    confidencesRef.current = [];
    durationRef.current = 0;
    setLiveTranscript("");
    setInterimTranscript("");
    setRecordDuration(0);
    setLastMetrics(null);
    setErrorMsg(null);
  };

  const formatTimer = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs < 10 ? "0" : ""}${secs}`;
  };

  const displayLive = [liveTranscript, interimTranscript].filter(Boolean).join(" ");

  return (
    <div className="bg-[#F8FAFC] border border-[#E5E9EF] rounded-2xl p-4 space-y-3">
      {/* Top Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Volume2 className="w-4 h-4 text-[#F5A623]" />
          <span className="text-xs font-semibold text-[#202B38]">
            Voice Answer Mode
          </span>
          <span className="text-[10px] text-[#8993A0] bg-white border border-[#E5E9EF] px-2 py-0.5 rounded-full font-medium">
            Noise Suppression + Pause Analysis
          </span>
        </div>

        {isRecording && (
          <div
            role="status"
            aria-live="polite"
            className="flex items-center gap-2 text-rose-600 text-xs font-mono font-bold animate-pulse bg-rose-50 px-2.5 py-1 rounded-full border border-rose-200"
          >
            <span className="w-2 h-2 rounded-full bg-rose-500 animate-ping" />
            REC {formatTimer(recordDuration)}
          </div>
        )}
      </div>

      {/* Browser Speech Recognition Unsupported Notice */}
      {!isSpeechSupported && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-start gap-2.5 bg-amber-50/90 border border-amber-200 rounded-xl p-3 text-amber-800 text-xs"
        >
          <Info className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <p className="font-semibold text-amber-900">
              Live speech transcription unavailable in this browser
            </p>
            <p className="text-amber-700 leading-relaxed text-[11px]">
              Your browser does not support speech recognition. Please use Google Chrome or Microsoft Edge for voice transcription. You can still record audio or type your answer.
            </p>
          </div>
        </div>
      )}

      {/* Primary Action Buttons */}
      <div className="flex flex-wrap items-center gap-3">
        {!isRecording ? (
          <button
            type="button"
            onClick={startRecording}
            disabled={disabled || isProcessing}
            aria-label="Start recording voice answer"
            className="flex items-center gap-2 px-4 py-2 bg-white hover:bg-slate-50 text-[#123E63] border border-[#E5E9EF] rounded-xl text-xs font-semibold transition shadow-sm disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-[#123E63]/20"
          >
            <Mic className="w-3.5 h-3.5 text-[#F5A623]" />
            <span>Record Voice Answer</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={stopRecording}
            aria-label="Stop recording and process speech"
            className="flex items-center gap-2 px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-semibold transition shadow-sm focus:outline-none focus:ring-2 focus:ring-rose-500/30"
          >
            <Square className="w-3.5 h-3.5 fill-current" />
            <span>Stop & Process Speech</span>
          </button>
        )}

        {isRecording && (
          <div className="flex items-center gap-2 text-[11px] text-[#8993A0]" aria-hidden="true">
            <span>Mic</span>
            <div className="w-20 h-2 bg-[#E5E9EF] rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-500 transition-all duration-100 rounded-full"
                style={{ width: `${micLevel}%` }}
              />
            </div>
          </div>
        )}

        {isProcessing && (
          <div className="flex items-center gap-2 text-xs text-[#123E63]">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-[#F5A623]" />
            <span className="font-medium">Analyzing fluency, fillers & pauses...</span>
          </div>
        )}
      </div>

      {/* Audio Playback Preview & Delivery Summary */}
      {audioPlaybackUrl && !isRecording && (
        <div className="bg-white border border-[#E5E9EF] rounded-xl p-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-[#123E63] flex items-center gap-1.5">
              <Volume2 className="w-3.5 h-3.5 text-[#F5A623]" />
              Audio Preview ({formatTimer(recordDuration)})
            </span>
            <button
              type="button"
              onClick={handleReRecord}
              disabled={disabled || isProcessing}
              aria-label="Discard recording and re-record"
              className="flex items-center gap-1.5 text-[11px] font-semibold text-[#8993A0] hover:text-[#123E63] transition px-2.5 py-1 rounded-lg hover:bg-slate-50 border border-transparent hover:border-[#E5E9EF] disabled:opacity-50"
            >
              <RotateCcw className="w-3 h-3 text-[#F5A623]" />
              <span>Re-record</span>
            </button>
          </div>
          <audio
            controls
            src={audioPlaybackUrl}
            className="w-full h-8 rounded"
            preload="metadata"
            aria-label="Recorded audio playback preview"
          />

          {lastMetrics && (lastMetrics.words_count || 0) > 0 && (
            <div className="flex flex-wrap gap-2 pt-1 text-[11px]">
              <span className="px-2 py-0.5 rounded-md bg-[#F1F3F6] text-[#123E63] font-semibold">
                {lastMetrics.speaking_rate_wpm} WPM
              </span>
              <span className="px-2 py-0.5 rounded-md bg-[#F1F3F6] text-[#202B38] font-medium">
                Fillers: {lastMetrics.filler_count ?? 0} ({lastMetrics.filler_rate_per_min ?? 0}/min)
              </span>
              <span className="px-2 py-0.5 rounded-md bg-[#F1F3F6] text-[#202B38] font-medium">
                Pauses: {lastMetrics.pause_count ?? 0} ({lastMetrics.total_pause_seconds ?? 0}s)
              </span>
              {lastMetrics.fluency_score !== null && lastMetrics.fluency_score !== undefined && (
                <span className="px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold">
                  Fluency: {Math.round(lastMetrics.fluency_score)}/100
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Live speech preview */}
      {isRecording && displayLive && (
        <div className="text-xs text-[#202B38] italic bg-white p-3 rounded-xl border border-[#E5E9EF]">
          <span className="text-[#123E63] font-semibold not-italic">Live Hearing: </span>
          &ldquo;{displayLive}&rdquo;
        </div>
      )}

      {/* Error message banner */}
      {errorMsg && (
        <div
          role="alert"
          aria-live="assertive"
          className="flex items-start gap-2 text-xs text-rose-600 bg-rose-50 p-3 rounded-xl border border-rose-200"
        >
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
          <span className="leading-relaxed">{errorMsg}</span>
        </div>
      )}
    </div>
  );
}
