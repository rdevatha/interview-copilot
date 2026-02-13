// ─── API Endpoint Paths ──────────────────────────────────────────────────────

export const API = {
  AUTH: {
    REGISTER: "/api/auth/register",
    REGISTER_COGNITO: "/api/auth/register/cognito",
    LOGIN: "/api/auth/login",
    REFRESH: "/api/auth/refresh",
  },
  USERS: {
    ME: "/api/users/me",
  },
  PLANS: "/api/plans",
  QUESTIONS: "/api/questions",
  FRAMEWORKS: "/api/frameworks",
  SESSIONS: "/api/sessions",
  TASKS: "/api/tasks",
} as const;

/** Build a resource path with an ID segment. */
export function apiPath(base: string, id: string): string {
  return `${base}/${id}`;
}

/** Session sub-resource helpers. */
export const sessionPath = {
  start: (id: string) => `${API.SESSIONS}/${id}/start`,
  end: (id: string) => `${API.SESSIONS}/${id}/end`,
  wsUrl: (id: string) => `${API.SESSIONS}/${id}/ws-url`,
  evaluation: (id: string) => `${API.SESSIONS}/${id}/evaluation`,
  transcript: (id: string) => `${API.SESSIONS}/${id}/transcript`,
  generateEvaluation: (id: string) =>
    `${API.SESSIONS}/${id}/evaluation/generate`,
  finalizeEvaluation: (id: string) =>
    `${API.SESSIONS}/${id}/evaluation/finalize`,
} as const;

export const planPath = {
  generateQuestions: (id: string) => `${API.PLANS}/${id}/generate-questions`,
} as const;

// ─── Client Route Paths ─────────────────────────────────────────────────────

export const ROUTES = {
  HOME: "/",
  LOGIN: "/login",
  REGISTER: "/register",
  DASHBOARD: "/dashboard",
  PLANS: "/plans",
  PLAN_DETAIL: "/plans/:id",
  PLAN_NEW: "/plans/new",
  QUESTIONS: "/questions",
  FRAMEWORKS: "/frameworks",
  SESSIONS: "/sessions",
  SESSION_DETAIL: "/sessions/:id",
  SESSION_LIVE: "/sessions/:id/live",
  SESSION_EVALUATION: "/sessions/:id/evaluation",
  SETTINGS: "/settings",
} as const;
