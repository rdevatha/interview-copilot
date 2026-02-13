// ─── Auth ────────────────────────────────────────────────────────────────────

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  name: string;
  org_name?: string;
}

// ─── User ────────────────────────────────────────────────────────────────────

export interface User {
  id: string;
  email: string;
  name: string;
  org_id: string;
  role: string;
  created_at: string;
}

// ─── Plan ────────────────────────────────────────────────────────────────────

export type PlanStatus = "draft" | "active" | "archived";

export interface Plan {
  id: string;
  org_id: string;
  creator_id: string;
  title: string;
  role_title: string;
  job_description: string;
  framework_id: string;
  status: PlanStatus;
  total_time_minutes: number;
  created_at: string;
  updated_at: string;
}

export interface PlanCreate {
  title: string;
  role_title: string;
  job_description?: string;
  framework_id?: string;
  total_time_minutes?: number;
  status?: PlanStatus;
}

export interface PlanUpdate {
  title?: string;
  role_title?: string;
  job_description?: string;
  framework_id?: string;
  total_time_minutes?: number;
  status?: PlanStatus;
}

// ─── Question ────────────────────────────────────────────────────────────────

export type QuestionDifficulty = "easy" | "medium" | "hard";

export interface Question {
  id: string;
  org_id: string;
  question: string;
  category: string;
  difficulty: QuestionDifficulty;
  expected_answer: string;
  eval_criteria: string[];
  scoring_rubric: string;
  time_estimate_min: number;
  follow_up_probes: string[];
  usage_count: number;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface QuestionCreate {
  question: string;
  category: string;
  difficulty: QuestionDifficulty;
  expected_answer: string;
  eval_criteria: string[];
  scoring_rubric: string;
  time_estimate_min: number;
  follow_up_probes?: string[];
  tags?: string[];
}

export interface QuestionUpdate {
  question?: string;
  category?: string;
  difficulty?: QuestionDifficulty;
  expected_answer?: string;
  eval_criteria?: string[];
  scoring_rubric?: string;
  time_estimate_min?: number;
  follow_up_probes?: string[];
  tags?: string[];
}

// ─── Framework ───────────────────────────────────────────────────────────────

export interface CompetencySchema {
  name: string;
  weight: number;
  description: string;
  behavioral_anchors: Record<string, string>;
}

export interface Framework {
  id: string;
  org_id: string;
  name: string;
  type: string;
  competencies: CompetencySchema[];
  is_template: boolean;
  created_at: string;
  updated_at: string;
}

export interface FrameworkCreate {
  name: string;
  type: string;
  competencies: CompetencySchema[];
  is_template?: boolean;
}

export interface FrameworkUpdate {
  name?: string;
  type?: string;
  competencies?: CompetencySchema[];
  is_template?: boolean;
}

// ─── Session ─────────────────────────────────────────────────────────────────

export type SessionStatus =
  | "created"
  | "live"
  | "completed"
  | "evaluated";

export interface Session {
  id: string;
  org_id: string;
  plan_id: string;
  candidate_name: string;
  candidate_email: string;
  status: SessionStatus;
  host_user_id: string;
  scheduled_at: string;
  started_at: string | null;
  ended_at: string | null;
  duration_minutes: number | null;
  recording_s3_key: string | null;
  transcript_s3_key: string | null;
  created_at: string;
}

export interface SessionCreate {
  plan_id: string;
  candidate_name: string;
  candidate_email: string;
  scheduled_at: string;
}

export interface SessionStartResponse {
  session_id: string;
  upload_urls: string[];
  agentcore_session_id: string;
}

// ─── Transcript ──────────────────────────────────────────────────────────────

export interface TranscriptSegment {
  speaker: string;
  text: string;
  start_time: number | string;
  end_time: number | string;
  confidence: number;
  is_final: boolean;
}

export interface TranscriptResponse {
  session_id: string;
  segments: TranscriptSegment[];
  total_segments: number;
}

// ─── Evaluation ──────────────────────────────────────────────────────────────

export interface CompetencyScore {
  name: string;
  score: number;
  strengths: string[];
  concerns: string[];
  evidence: string[];
}

export type EvaluationStatus = "draft" | "generated" | "finalized";

export interface Evaluation {
  id: string;
  session_id: string;
  org_id: string;
  overall_score: number;
  recommendation: string;
  competency_scores: CompetencyScore[];
  interviewer_notes: string;
  ai_summary: string;
  evidence_citations: string[];
  status: EvaluationStatus;
  generated_at: string;
}

export interface EvaluationUpdate {
  overall_score?: number;
  recommendation?: string;
  competency_scores?: CompetencyScore[];
  interviewer_notes?: string;
  status?: EvaluationStatus;
}

// ─── Task ────────────────────────────────────────────────────────────────────

export type TaskStatusValue = "pending" | "running" | "completed" | "failed";

export interface TaskStatus {
  id: string;
  task_type: string;
  status: TaskStatusValue;
  result: unknown;
  error: string | null;
  created_at: string;
  updated_at: string;
}

// ─── Pagination ──────────────────────────────────────────────────────────────

export interface PaginatedResponse<T> {
  items: T[];
  next_cursor: string | null;
}
