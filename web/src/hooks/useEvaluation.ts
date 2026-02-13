import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import api from "@/lib/api";
import { sessionPath } from "@/lib/constants";
import type { Evaluation, EvaluationUpdate, TaskStatus, TranscriptResponse } from "@/types/api";

const EVALUATION_KEY = "evaluation";

export function useEvaluation(sessionId: string | undefined) {
  return useQuery({
    queryKey: [EVALUATION_KEY, sessionId],
    queryFn: async () => {
      try {
        const { data } = await api.get<Evaluation>(
          sessionPath.evaluation(sessionId!),
        );
        return data;
      } catch (err: unknown) {
        // 404 means no evaluation exists yet — return null instead of throwing
        if (
          err &&
          typeof err === "object" &&
          "response" in err &&
          (err as { response?: { status?: number } }).response?.status === 404
        ) {
          return null;
        }
        throw err;
      }
    },
    enabled: !!sessionId,
    // Session end triggers async generation; poll until an evaluation exists.
    refetchInterval: (query) => (query.state.data === null ? 5000 : false),
  });
}

export function useUpdateEvaluation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      sessionId,
      ...payload
    }: EvaluationUpdate & { sessionId: string }) => {
      const { data } = await api.put<Evaluation>(
        sessionPath.evaluation(sessionId),
        payload,
      );
      return data;
    },
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({
        queryKey: [EVALUATION_KEY, variables.sessionId],
      });
    },
  });
}

export function useTranscript(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["transcript", sessionId],
    queryFn: async () => {
      const { data } = await api.get<TranscriptResponse>(
        sessionPath.transcript(sessionId!),
      );
      return data;
    },
    enabled: !!sessionId,
  });
}

export function useGenerateEvaluation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (sessionId: string) => {
      const { data } = await api.post<TaskStatus>(
        sessionPath.generateEvaluation(sessionId),
      );
      return data;
    },
    onSuccess: (_data, sessionId) => {
      void qc.invalidateQueries({
        queryKey: [EVALUATION_KEY, sessionId],
      });
    },
  });
}

export function useFinalizeEvaluation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (sessionId: string) => {
      const { data } = await api.post<Evaluation>(
        sessionPath.finalizeEvaluation(sessionId),
      );
      return data;
    },
    onSuccess: (_data, sessionId) => {
      void qc.invalidateQueries({
        queryKey: [EVALUATION_KEY, sessionId],
      });
    },
  });
}
