// ─── Client → Server Events ──────────────────────────────────────────────────

export interface WsTranscriptEvent {
  type: "transcript";
  speaker: string;
  text: string;
  start_time: number | string;
  end_time: number | string;
  confidence?: number;
  is_final?: boolean;
}

export interface WsAudioChunkEvent {
  type: "audio";
  channel: string;
  data: string; // base64-encoded audio
  sample_rate: number;
}

export type WsActionType = "request_suggestion" | "mark_asked" | "dismiss";

export interface WsActionEvent {
  type: "action";
  action: WsActionType;
  payload: Record<string, unknown>;
}

export type WsClientMessage =
  | WsTranscriptEvent
  | WsAudioChunkEvent
  | WsActionEvent;

// ─── Server → Client Events ──────────────────────────────────────────────────

export interface WsSuggestionEvent {
  type: "suggestion";
  suggestion_type: string;
  content: string;
  question_ref: string;
  rationale: string;
  metadata: Record<string, unknown>;
}

export interface WsTranscriptServerEvent {
  type: "transcript";
  speaker: string;
  text: string;
  start_time: number | string;
  end_time: number | string;
  confidence: number;
  is_final: boolean;
}

export type PaceStatus = "on_track" | "behind" | "ahead";

export interface WsProgressEvent {
  type: "progress";
  elapsed_minutes: number;
  questions_asked: number;
  total_questions: number;
  competencies_covered: string[];
  time_elapsed_min: number;
  pace_status: PaceStatus;
  message: string;
}

export interface WsErrorEvent {
  type: "error";
  message: string;
  code: string;
}

export type WsServerMessage =
  | WsTranscriptServerEvent
  | WsSuggestionEvent
  | WsProgressEvent
  | WsErrorEvent;

// ─── Union ───────────────────────────────────────────────────────────────────

export type WsMessage = WsClientMessage | WsServerMessage;
