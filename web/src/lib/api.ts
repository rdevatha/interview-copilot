import axios from "axios";
import { fetchAuthSession } from "aws-amplify/auth";

const api = axios.create({
  baseURL: (import.meta.env.VITE_API_BASE_URL as string) || "",
  headers: {
    "Content-Type": "application/json",
  },
});

// ─── Request interceptor: attach Cognito ID token ───────────────────────────
// We use the ID token (not access token) because it carries email, name, and
// aud claims that the backend needs for user enrichment from DynamoDB.

api.interceptors.request.use(async (config) => {
  try {
    const session = await fetchAuthSession();
    const token = session.tokens?.idToken?.toString();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  } catch {
    // No active session — let the request proceed without auth header.
  }
  return config;
});

// ─── Response interceptor: handle 401 ────────────────────────────────────────

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      // Attempt a silent token refresh via Amplify, then retry once.
      const originalRequest = error.config as
        | (typeof error.config & { _retry?: boolean })
        | undefined;
      if (originalRequest && !originalRequest._retry) {
        originalRequest._retry = true;
        try {
          const session = await fetchAuthSession({ forceRefresh: true });
          const token = session.tokens?.idToken?.toString();
          if (token && originalRequest.headers) {
            originalRequest.headers.Authorization = `Bearer ${token}`;
            return api(originalRequest);
          }
        } catch {
          // Refresh failed — fall through to reject.
        }
      }
    }
    return Promise.reject(error);
  },
);

export default api;
