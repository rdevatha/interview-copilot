import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import api from "@/lib/api";
import { sessionPath } from "@/lib/constants";
import {
  Radio,
  PhoneOff,
  Wifi,
  WifiOff,
  Loader2,
  ArrowLeft,
  AlertTriangle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";

import { useSession, useStartSession, useEndSession } from "@/hooks/useSessions";
import { usePlan } from "@/hooks/usePlans";
import { useQuestions } from "@/hooks/useQuestions";
import { useWebSocket } from "@/hooks/useWebSocket";
import { useSessionStore } from "@/stores/sessionStore";

import { QuestionGuide } from "@/components/live/QuestionGuide";
import { TranscriptPanel } from "@/components/live/TranscriptPanel";
import { SuggestionPanel } from "@/components/live/SuggestionPanel";
import { ProgressTracker } from "@/components/live/ProgressTracker";
import { AudioControls } from "@/components/live/AudioControls";

const TARGET_SAMPLE_RATE = 16000;
const PROCESSOR_BUFFER_SIZE = 4096;

function mixToMono(input: AudioBuffer): Float32Array {
  const channels = input.numberOfChannels;
  const mono = new Float32Array(input.length);
  for (let c = 0; c < channels; c += 1) {
    const data = input.getChannelData(c);
    for (let i = 0; i < data.length; i += 1) {
      mono[i] += data[i] / channels;
    }
  }
  return mono;
}

function downsampleFloat32(
  input: Float32Array,
  inputSampleRate: number,
  targetSampleRate: number,
): Int16Array {
  if (targetSampleRate >= inputSampleRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }

  const ratio = inputSampleRate / targetSampleRate;
  const outLength = Math.max(1, Math.floor(input.length / ratio));
  const out = new Int16Array(outLength);
  let outOffset = 0;
  let inputOffset = 0;

  while (outOffset < outLength) {
    const nextOffset = Math.floor((outOffset + 1) * ratio);
    let accum = 0;
    let count = 0;
    for (let i = inputOffset; i < nextOffset && i < input.length; i += 1) {
      accum += input[i];
      count += 1;
    }
    const sample = count > 0 ? accum / count : 0;
    const clipped = Math.max(-1, Math.min(1, sample));
    out[outOffset] = clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff;
    outOffset += 1;
    inputOffset = nextOffset;
  }
  return out;
}

function pcm16ToBase64(pcm: Int16Array): string {
  const bytes = new Uint8Array(pcm.buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

export default function LiveSessionPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  // ─── Data queries ──────────────────────────────────────────────────────────
  const { data: session, isLoading: sessionLoading } = useSession(id);
  const { data: plan } = usePlan(session?.plan_id);
  const { data: questionsData } = useQuestions(session?.plan_id);
  const questions = questionsData?.items ?? [];

  // ─── Mutations ─────────────────────────────────────────────────────────────
  const startSession = useStartSession();
  const endSession = useEndSession();

  // ─── WebSocket ─────────────────────────────────────────────────────────────
  const { connect, disconnect, sendAudio, sendAction } = useWebSocket();

  // ─── Store ─────────────────────────────────────────────────────────────────
  const wsStatus = useSessionStore((s) => s.wsStatus);
  const transcriptSegments = useSessionStore((s) => s.transcriptSegments);
  const suggestions = useSessionStore((s) => s.suggestions);
  const progress = useSessionStore((s) => s.progress);
  const questionsAsked = useSessionStore((s) => s.questionsAsked);
  const isRecording = useSessionStore((s) => s.isRecording);
  const setIsRecording = useSessionStore((s) => s.setIsRecording);
  const markAsked = useSessionStore((s) => s.markAsked);
  const dismissSuggestion = useSessionStore((s) => s.dismissSuggestion);
  const reset = useSessionStore((s) => s.reset);

  // ─── Local state ───────────────────────────────────────────────────────────
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [showEndDialog, setShowEndDialog] = useState(false);
  const [isEnding, setIsEnding] = useState(false);
  const [initError, setInitError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const hasStartedRef = useRef(false);
  const initialSuggestionRequestedRef = useRef(false);
  const sessionStartEpochMsRef = useRef<number>(Date.now());
  const audioContextRef = useRef<AudioContext | null>(null);
  const processingNodesRef = useRef<Array<{
    source: MediaStreamAudioSourceNode;
    processor: ScriptProcessorNode;
    sink: GainNode;
  }>>([]);
  const micStreamRef = useRef<MediaStream | null>(null);
  const systemStreamRef = useRef<MediaStream | null>(null);
  const isStreamingAudioRef = useRef(false);

  // ─── Start session and WebSocket on mount ──────────────────────────────────
  useEffect(() => {
    if (!id || hasStartedRef.current || sessionLoading) return;
    if (!session) return;
    const currentSession = session;
    hasStartedRef.current = true;

    async function init() {
      try {
        if (currentSession.status === "completed" || currentSession.status === "evaluated") {
          navigate(`/sessions/${id}/review`, { replace: true });
          return;
        }
        if (currentSession.status !== "created" && currentSession.status !== "live") {
          setInitError(`Session is in '${currentSession.status}' state and cannot be joined.`);
          return;
        }

        // 1. Start the session if needed (transition to "live")
        if (currentSession.status === "created") {
          await startSession.mutateAsync(id!);
        }

        // 2. Get a pre-signed WebSocket URL from the backend
        //    This calls AgentCore SDK to generate a SigV4-signed URL
        let wsConnected = false;

        // Provider function to fetch a fresh pre-signed URL (for reconnection)
        const fetchWsUrl = async (): Promise<string | null> => {
          try {
            const { data } = await api.post<{ ws_url: string; expires_in: number }>(
              sessionPath.wsUrl(id!),
            );
            return data.ws_url || null;
          } catch (err) {
            console.warn("[LiveSession] Failed to fetch WS URL", err);
            return null;
          }
        };

        try {
          const wsUrl = await fetchWsUrl();
          if (wsUrl) {
            // Pre-signed URL already contains auth — no token needed.
            // Pass fetchWsUrl so reconnection gets a fresh (non-expired) URL.
            connect(wsUrl, "", fetchWsUrl);
            wsConnected = true;
          }
        } catch (wsErr) {
          console.warn("[LiveSession] Could not get WebSocket URL; AI copilot unavailable.", wsErr);
        }

        // 3. Start timer (audio capture starts when interviewer clicks Mic On)
        const startedAtMs = currentSession.started_at ? Date.parse(currentSession.started_at) : NaN;
        sessionStartEpochMsRef.current = Number.isNaN(startedAtMs)
          ? Date.now()
          : startedAtMs;
        setElapsedSeconds(
          Math.max(
            0,
            Math.floor((Date.now() - sessionStartEpochMsRef.current) / 1000),
          ),
        );
        setIsRecording(false);
        timerRef.current = setInterval(() => {
          setElapsedSeconds((prev) => prev + 1);
        }, 1000);

        toast.success("Session started", {
          description: wsConnected
            ? "AI copilot connected. Click Mic On and share meeting audio to capture both sides."
            : "Copilot is not available yet. You can still prepare your questions.",
        });
      } catch (err) {
        console.error("Failed to start session:", err);
        const msg = err instanceof Error ? err.message : "Please try again.";
        setInitError(msg);
        toast.error("Failed to start session", { description: msg });
      }
    }

    void init();

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      isStreamingAudioRef.current = false;
      for (const node of processingNodesRef.current) {
        try {
          node.processor.onaudioprocess = null;
          node.source.disconnect();
          node.processor.disconnect();
          node.sink.disconnect();
        } catch {
          // Ignore teardown errors during unmount.
        }
      }
      processingNodesRef.current = [];
      for (const track of micStreamRef.current?.getTracks() ?? []) track.stop();
      for (const track of systemStreamRef.current?.getTracks() ?? []) track.stop();
      micStreamRef.current = null;
      systemStreamRef.current = null;
      if (audioContextRef.current && audioContextRef.current.state !== "closed") {
        void audioContextRef.current.close();
      }
      audioContextRef.current = null;
      disconnect();
      reset();
      initialSuggestionRequestedRef.current = false;
    };
  }, [id, navigate, reset, session, sessionLoading]); // eslint-disable-line react-hooks/exhaustive-deps

  const stopAudioCapture = useCallback(() => {
    isStreamingAudioRef.current = false;

    for (const node of processingNodesRef.current) {
      try {
        node.processor.onaudioprocess = null;
        node.source.disconnect();
        node.processor.disconnect();
        node.sink.disconnect();
      } catch {
        // Ignore teardown errors during shutdown.
      }
    }
    processingNodesRef.current = [];

    for (const track of micStreamRef.current?.getTracks() ?? []) {
      track.stop();
    }
    for (const track of systemStreamRef.current?.getTracks() ?? []) {
      track.stop();
    }
    micStreamRef.current = null;
    systemStreamRef.current = null;

    const ctx = audioContextRef.current;
    audioContextRef.current = null;
    if (ctx && ctx.state !== "closed") {
      void ctx.close();
    }
  }, []);

  const startAudioCapture = useCallback(async () => {
    if (isStreamingAudioRef.current) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Browser does not support microphone capture.");
    }

    const micStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });
    micStreamRef.current = micStream;

    let systemStream: MediaStream | null = null;
    if (navigator.mediaDevices.getDisplayMedia) {
      try {
        systemStream = await navigator.mediaDevices.getDisplayMedia({
          video: true,
          audio: true,
        });
        systemStreamRef.current = systemStream;
        // We only need audio from display capture.
        for (const track of systemStream.getVideoTracks()) {
          track.enabled = false;
        }
      } catch (err) {
        console.warn("[Audio] system audio capture not enabled", err);
        toast.warning("Candidate audio was not shared", {
          description: "Share your meeting tab/window with audio to capture candidate speech.",
        });
      }
    }

    const AudioContextCtor = window.AudioContext || (window as typeof window & {
      webkitAudioContext?: typeof AudioContext;
    }).webkitAudioContext;
    if (!AudioContextCtor) {
      throw new Error("Browser does not support Web Audio capture.");
    }
    const audioContext = new AudioContextCtor();
    audioContextRef.current = audioContext;

    const attachStream = (stream: MediaStream, channel: "interviewer" | "candidate") => {
      if (!stream.getAudioTracks().length) return;
      const source = audioContext.createMediaStreamSource(stream);
      const processor = audioContext.createScriptProcessor(
        PROCESSOR_BUFFER_SIZE,
        1,
        1,
      );
      const sink = audioContext.createGain();
      sink.gain.value = 0;

      processor.onaudioprocess = (event) => {
        if (!isStreamingAudioRef.current) return;
        if (wsStatus !== "connected") return;
        const mono = mixToMono(event.inputBuffer);
        const pcm16 = downsampleFloat32(
          mono,
          audioContext.sampleRate,
          TARGET_SAMPLE_RATE,
        );
        if (!pcm16.length) return;

        sendAudio({
          channel,
          data: pcm16ToBase64(pcm16),
          sample_rate: TARGET_SAMPLE_RATE,
        });
      };

      source.connect(processor);
      processor.connect(sink);
      sink.connect(audioContext.destination);
      processingNodesRef.current.push({ source, processor, sink });
    };

    attachStream(micStream, "interviewer");
    if (systemStream && systemStream.getAudioTracks().length > 0) {
      attachStream(systemStream, "candidate");
    } else {
      toast.warning("Mic-only capture active", {
        description: "Share meeting audio to capture candidate speech as well.",
      });
    }

    isStreamingAudioRef.current = true;
  }, [sendAudio, wsStatus]);

  // If websocket drops while recording, stop capture to avoid local buffering.
  useEffect(() => {
    if (wsStatus !== "connected" && isRecording) {
      stopAudioCapture();
      setIsRecording(false);
      toast.error("Audio capture stopped", {
        description: "Connection to copilot was lost. Reconnect and start capture again.",
      });
    }
  }, [isRecording, setIsRecording, stopAudioCapture, wsStatus]);

  useEffect(() => {
    if (wsStatus !== "connected") return;
    if (initialSuggestionRequestedRef.current) return;
    if (suggestions.length > 0) return;
    initialSuggestionRequestedRef.current = true;
    sendAction("request_suggestion");
  }, [wsStatus, suggestions.length, sendAction]);

  // ─── Handlers ──────────────────────────────────────────────────────────────
  const handleToggleRecording = useCallback(async () => {
    if (!isRecording) {
      if (wsStatus !== "connected") {
        toast.error("Copilot is not connected", {
          description: "Wait for connection before starting audio capture.",
        });
        return;
      }
      try {
        await startAudioCapture();
        setIsRecording(true);
      } catch (err) {
        console.error("Failed to start audio capture:", err);
        toast.error("Failed to start audio capture", {
          description: err instanceof Error ? err.message : "Check microphone and screen-share permissions.",
        });
        stopAudioCapture();
        setIsRecording(false);
      }
      return;
    }

    stopAudioCapture();
    setIsRecording(false);
  }, [
    isRecording,
    setIsRecording,
    startAudioCapture,
    stopAudioCapture,
    wsStatus,
  ]);

  const handleMarkAsked = useCallback(
    (questionId: string) => {
      markAsked(questionId);
      sendAction("mark_asked", { question_id: questionId });
    },
    [markAsked, sendAction],
  );

  const handleDismissSuggestion = useCallback(
    (questionRef: string) => {
      dismissSuggestion(questionRef);
      sendAction("dismiss", { question_ref: questionRef });
    },
    [dismissSuggestion, sendAction],
  );

  const handleEndInterview = useCallback(async () => {
    if (!id) return;
    setIsEnding(true);
    try {
      stopAudioCapture();
      setIsRecording(false);
      await endSession.mutateAsync(id);
      if (timerRef.current) clearInterval(timerRef.current);
      disconnect();
      toast.success("Interview ended");
      navigate(`/sessions/${id}/review`);
    } catch (err) {
      console.error("Failed to end session:", err);
      toast.error("Failed to end session");
    } finally {
      setIsEnding(false);
      setShowEndDialog(false);
    }
  }, [disconnect, endSession, id, navigate, setIsRecording, stopAudioCapture]);

  // ─── Connection status helpers ─────────────────────────────────────────────
  const isConnected = wsStatus === "connected";

  // ─── Error state ──────────────────────────────────────────────────────────
  if (initError) {
    return (
      <div className="flex h-screen w-screen flex-col items-center justify-center gap-4 bg-slate-950 text-slate-100">
        <AlertTriangle className="h-12 w-12 text-red-400" />
        <h2 className="text-lg font-semibold">Failed to Start Session</h2>
        <p className="max-w-md text-center text-sm text-slate-400">
          {initError}
        </p>
        <Button
          variant="outline"
          className="gap-2 border-slate-700 text-slate-300"
          onClick={() => navigate("/sessions")}
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Sessions
        </Button>
      </div>
    );
  }

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
      {/* ─── Header Bar ─────────────────────────────────────────────────────── */}
      <header className="flex items-center justify-between border-b border-slate-800 bg-slate-900/95 px-4 py-2 backdrop-blur">
        <div className="flex items-center gap-4">
          {/* Recording indicator */}
          <div className="flex items-center gap-2">
            {isRecording ? (
              <Badge
                variant="destructive"
                className="gap-1.5 bg-red-600/90 px-2.5 py-0.5 text-xs font-semibold"
              >
                <Radio className="h-3 w-3 animate-pulse" />
                REC
              </Badge>
            ) : (
              <Badge
                variant="secondary"
                className="gap-1.5 bg-slate-700 px-2.5 py-0.5 text-xs"
              >
                <Radio className="h-3 w-3" />
                PAUSED
              </Badge>
            )}
          </div>

          <Separator orientation="vertical" className="h-5 bg-slate-700" />

          {/* Session info */}
          <div className="flex items-center gap-2 text-sm">
            <span className="font-medium text-slate-200">
              {session?.candidate_name ?? "Loading..."}
            </span>
            {plan && (
              <>
                <span className="text-slate-600">|</span>
                <span className="text-slate-400">{plan.title}</span>
              </>
            )}
          </div>

          <Separator orientation="vertical" className="h-5 bg-slate-700" />

          {/* Connection indicator */}
          <div className="flex items-center gap-1.5">
            {isConnected ? (
              <Wifi className="h-3.5 w-3.5 text-emerald-400" />
            ) : wsStatus === "connecting" || wsStatus === "reconnecting" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-400" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-red-400" />
            )}
            <span
              className={cn(
                "text-xs",
                isConnected
                  ? "text-emerald-400"
                  : wsStatus === "connecting" || wsStatus === "reconnecting"
                    ? "text-amber-400"
                    : "text-red-400",
              )}
            >
              {wsStatus === "connected"
                ? "Connected"
                : wsStatus === "connecting"
                  ? "Connecting..."
                  : wsStatus === "reconnecting"
                    ? "Reconnecting..."
                    : "Disconnected"}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <AudioControls
            isRecording={isRecording}
            onToggle={handleToggleRecording}
          />
          <Button
            variant="outline"
            size="sm"
            className="gap-2 border-red-800 bg-red-950/30 text-red-300 hover:bg-red-900/50 hover:text-red-200"
            onClick={() => setShowEndDialog(true)}
          >
            <PhoneOff className="h-4 w-4" />
            End Interview
          </Button>
        </div>
      </header>

      {/* ─── Main 3-Column Layout ───────────────────────────────────────────── */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left: Question Guide (20%) */}
        <aside className="w-[20%] min-w-[240px] border-r border-slate-800 bg-slate-900/50">
          <QuestionGuide
            questions={questions}
            questionsAsked={questionsAsked}
            onMarkAsked={handleMarkAsked}
          />
        </aside>

        {/* Center: Transcript (50%) */}
        <main className="flex-1 bg-slate-950">
          <TranscriptPanel segments={transcriptSegments} />
        </main>

        {/* Right: AI Suggestions (30%) */}
        <aside className="w-[30%] min-w-[280px] border-l border-slate-800 bg-slate-900/50">
          <SuggestionPanel
            suggestions={suggestions}
            onDismiss={handleDismissSuggestion}
          />
        </aside>
      </div>

      {/* ─── Bottom Progress Bar ────────────────────────────────────────────── */}
      <ProgressTracker progress={progress} elapsedSeconds={elapsedSeconds} />

      {/* ─── End Interview Confirmation Dialog ──────────────────────────────── */}
      <Dialog open={showEndDialog} onOpenChange={setShowEndDialog}>
        <DialogContent className="border-slate-700 bg-slate-900 text-slate-100 sm:max-w-md">
          <DialogHeader>
            <DialogTitle>End Interview?</DialogTitle>
            <DialogDescription className="text-slate-400">
              This will stop recording and finalize the session. The transcript
              and AI evaluation will be available for review.
            </DialogDescription>
          </DialogHeader>
          <div className="rounded-lg border border-slate-700 bg-slate-800/50 p-3 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-400">Questions asked</span>
              <span className="font-medium">
                {questionsAsked.length}/{questions.length}
              </span>
            </div>
            <div className="mt-1 flex justify-between">
              <span className="text-slate-400">Duration</span>
              <span className="font-mono font-medium">
                {Math.floor(elapsedSeconds / 60)}m {elapsedSeconds % 60}s
              </span>
            </div>
          </div>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button
              variant="ghost"
              className="text-slate-300 hover:bg-slate-800 hover:text-slate-100"
              onClick={() => setShowEndDialog(false)}
            >
              Continue Interview
            </Button>
            <Button
              variant="destructive"
              className="gap-2"
              onClick={handleEndInterview}
              disabled={isEnding}
            >
              {isEnding && <Loader2 className="h-4 w-4 animate-spin" />}
              End Interview
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
