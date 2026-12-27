"use client";

import React, { useState, useRef, useEffect } from "react";
import { Mic, Square, Loader2, Volume2, RotateCcw, Info, AlertCircle } from "lucide-react";
import { getApiBaseUrl } from "@/lib/api";
import { AudioUploadResponse } from "@/types/interview";

interface VoiceRecorderProps {
  sessionId: string;
  questionId?: string;
  onTranscriptReady: (transcript: string, metrics: any, duration: number) => void;
  disabled?: boolean;
}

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
  const [isSpeechSupported, setIsSpeechSupported] = useState<boolean>(true);
  const [audioPlaybackUrl, setAudioPlaybackUrl] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const recognitionRef = useRef<any>(null);
  const audioPlaybackUrlRef = useRef<string | null>(null);

  // Initialize Web Speech API if supported
  useEffect(() => {
    if (typeof window !== "undefined") {
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

      if (!SpeechRecognition) {
        setIsSpeechSupported(false);
      } else {
        setIsSpeechSupported(true);
        try {
          const recognition = new SpeechRecognition();
          recognition.continuous = true;
          recognition.interimResults = true;
          recognition.lang = "en-US";

          recognition.onresult = (event: any) => {
            let currentText = "";
            for (let i = 0; i < event.results.length; i++) {
              currentText += event.results[i][0].transcript + " ";
            }
            setLiveTranscript(currentText.trim());
          };

          recognition.onerror = (e: any) => {
            // Non-fatal warning: keep recording so audio and typed fallback are never lost
            console.warn("Speech recognition warning:", e.error);
          };

          recognitionRef.current = recognition;
        } catch (initErr) {
          console.warn("Speech recognition initialization error:", initErr);
          setIsSpeechSupported(false);
        }
      }
    }

    return () => {
      // Deterministic cleanup on component unmount
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {}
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
  }, []);

  // Reset audio playback and transient recording state when question or session changes
  useEffect(() => {
    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
      audioPlaybackUrlRef.current = null;
    }
    setAudioPlaybackUrl(null);
    setLiveTranscript("");
    setRecordDuration(0);
    setErrorMsg(null);
  }, [sessionId, questionId]);

  const startRecording = async () => {
    setErrorMsg(null);
    setLiveTranscript("");
    setRecordDuration(0);
    audioChunksRef.current = [];

    // Revoke previous audio preview URL safely
    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
      audioPlaybackUrlRef.current = null;
      setAudioPlaybackUrl(null);
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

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
        // Collect chunks safely before releasing microphone hardware tracks
        const chunks = [...audioChunksRef.current];
        const blobType = mediaRecorder.mimeType || "audio/webm";
        const audioBlob = new Blob(chunks, { type: blobType });

        // Release microphone tracks safely after Blob construction
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;

        await handleRecordingFinalized(audioBlob);
      };

      mediaRecorder.start(250); // Slice chunks every 250ms
      setIsRecording(true);

      // Start duration timer
      const startTimestamp = Date.now();
      timerIntervalRef.current = setInterval(() => {
        setRecordDuration(Math.floor((Date.now() - startTimestamp) / 1000));
      }, 1000);

      // Start Web Speech recognition if supported
      if (recognitionRef.current) {
        try {
          recognitionRef.current.start();
        } catch (recErr) {
          console.warn("Could not start speech recognition:", recErr);
        }
      }
    } catch (err: any) {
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
    if (timerIntervalRef.current) {
      clearInterval(timerIntervalRef.current);
      timerIntervalRef.current = null;
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {}
    }

    if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  };

  const handleRecordingFinalized = async (audioBlob: Blob) => {
    // Validate non-empty recording
    if (!audioBlob || audioBlob.size < 100 || recordDuration < 1) {
      setErrorMsg("Recording was too short or silent. Please speak your answer and try again.");
      audioChunksRef.current = [];
      return;
    }

    // Create safe object URL for audio playback preview without interrupting user
    if (audioPlaybackUrlRef.current) {
      URL.revokeObjectURL(audioPlaybackUrlRef.current);
    }
    const newUrl = URL.createObjectURL(audioBlob);
    audioPlaybackUrlRef.current = newUrl;
    setAudioPlaybackUrl(newUrl);

    // Upload audio for speech delivery metrics & transcription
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
      formData.append("duration_seconds", recordDuration.toString());
      formData.append("transcription_text", liveTranscript);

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
      onTranscriptReady(data.transcript, data.delivery_metrics, data.duration_seconds);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to process audio analysis.");
      if (liveTranscript) {
        onTranscriptReady(liveTranscript, {}, recordDuration);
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
    setLiveTranscript("");
    setRecordDuration(0);
    setErrorMsg(null);
  };

  const formatTimer = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs < 10 ? "0" : ""}${secs}`;
  };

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
            AI Speech Analysis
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
              Your browser does not support speech recognition. Please use Google Chrome or Microsoft Edge for voice transcription. You can still type your answer.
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

        {isProcessing && (
          <div className="flex items-center gap-2 text-xs text-[#123E63]">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-[#F5A623]" />
            <span className="font-medium">Analyzing delivery metrics...</span>
          </div>
        )}
      </div>

      {/* Audio Playback Preview */}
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
        </div>
      )}

      {/* Live speech preview */}
      {isRecording && liveTranscript && (
        <div className="text-xs text-[#202B38] italic bg-white p-3 rounded-xl border border-[#E5E9EF]">
          <span className="text-[#123E63] font-semibold not-italic">Live Hearing: </span>
          &ldquo;{liveTranscript}&rdquo;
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
