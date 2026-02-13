import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import api from "@/lib/api";
import { API, apiPath, sessionPath } from "@/lib/constants";
import type {
  Session,
  SessionCreate,
  SessionStartResponse,
  PaginatedResponse,
} from "@/types/api";

const SESSIONS_KEY = "sessions";

export function useSessions(limit = 50, planId?: string) {
  return useQuery({
    queryKey: [SESSIONS_KEY, { limit, planId }],
    queryFn: async () => {
      const { data } = await api.get<PaginatedResponse<Session>>(
        API.SESSIONS,
        { params: { limit, plan_id: planId } },
      );
      return data;
    },
  });
}

export function useSession(id: string | undefined) {
  return useQuery({
    queryKey: [SESSIONS_KEY, id],
    queryFn: async () => {
      const { data } = await api.get<Session>(apiPath(API.SESSIONS, id!));
      return data;
    },
    enabled: !!id,
  });
}

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: SessionCreate) => {
      const { data } = await api.post<Session>(API.SESSIONS, payload);
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [SESSIONS_KEY] });
    },
  });
}

export function useStartSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { data } = await api.post<SessionStartResponse>(
        sessionPath.start(id),
      );
      return data;
    },
    onSuccess: (_data, id) => {
      void qc.invalidateQueries({ queryKey: [SESSIONS_KEY, id] });
    },
  });
}

export function useEndSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.post(sessionPath.end(id));
    },
    onSuccess: (_data, id) => {
      void qc.invalidateQueries({ queryKey: [SESSIONS_KEY] });
      void qc.invalidateQueries({ queryKey: [SESSIONS_KEY, id] });
    },
  });
}
