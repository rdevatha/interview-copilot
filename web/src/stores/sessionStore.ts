import { create } from "zustand";
import type { TranscriptSegment } from "@/types/api";
import type { WsSuggestionEvent, WsProgressEvent } from "@/types/websocket";

export type WsConnectionStatus =
  | "disconnected"
  | "connecting"
  | "connected"
  | "reconnecting";

export interface SessionState {
  sessionId: string | null;
  wsStatus: WsConnectionStatus;
  transcriptSegments: TranscriptSegment[];
  suggestions: WsSuggestionEvent[];
  activeSuggestion: WsSuggestionEvent | null;
  progress: WsProgressEvent | null;
  questionsAsked: string[];
  isRecording: boolean;

  // Setters
  setSessionId: (id: string | null) => void;
  setWsStatus: (status: WsConnectionStatus) => void;
  setIsRecording: (recording: boolean) => void;

  // Actions
  addTranscript: (segment: TranscriptSegment) => void;
  addSuggestion: (suggestion: WsSuggestionEvent) => void;
  setProgress: (progress: WsProgressEvent) => void;
  markAsked: (questionRef: string) => void;
  dismissSuggestion: (questionRef: string) => void;
  reset: () => void;
}

const initialState = {
  sessionId: null,
  wsStatus: "disconnected" as WsConnectionStatus,
  transcriptSegments: [],
  suggestions: [],
  activeSuggestion: null,
  progress: null,
  questionsAsked: [],
  isRecording: false,
};

export const useSessionStore = create<SessionState>()((set) => ({
  ...initialState,

  setSessionId: (id) => set({ sessionId: id }),
  setWsStatus: (status) => set({ wsStatus: status }),
  setIsRecording: (recording) => set({ isRecording: recording }),

  addTranscript: (segment) =>
    set((state) => ({
      transcriptSegments: [...state.transcriptSegments, segment],
    })),

  addSuggestion: (suggestion) =>
    set((state) => ({
      suggestions: [...state.suggestions, suggestion],
      activeSuggestion: suggestion,
    })),

  setProgress: (progress) => set({ progress }),

  markAsked: (questionRef) =>
    set((state) => ({
      questionsAsked: [...state.questionsAsked, questionRef],
      activeSuggestion:
        state.activeSuggestion?.question_ref === questionRef
          ? null
          : state.activeSuggestion,
    })),

  dismissSuggestion: (questionRef) =>
    set((state) => ({
      suggestions: state.suggestions.filter(
        (s) => s.question_ref !== questionRef,
      ),
      activeSuggestion:
        state.activeSuggestion?.question_ref === questionRef
          ? null
          : state.activeSuggestion,
    })),

  reset: () => set(initialState),
}));
