import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import api from "@/lib/api";
import { API, apiPath } from "@/lib/constants";
import type {
  Question,
  QuestionCreate,
  QuestionUpdate,
  PaginatedResponse,
} from "@/types/api";

const QUESTIONS_KEY = "questions";

export function useQuestions(planId?: string, limit = 50) {
  return useQuery({
    queryKey: [QUESTIONS_KEY, { planId, limit }],
    queryFn: async () => {
      const { data } = await api.get<PaginatedResponse<Question>>(
        API.QUESTIONS,
        { params: { plan_id: planId, limit } },
      );
      return data;
    },
  });
}

export function useQuestion(id: string | undefined) {
  return useQuery({
    queryKey: [QUESTIONS_KEY, id],
    queryFn: async () => {
      const { data } = await api.get<Question>(apiPath(API.QUESTIONS, id!));
      return data;
    },
    enabled: !!id,
  });
}

export function useCreateQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: QuestionCreate) => {
      const { data } = await api.post<Question>(API.QUESTIONS, payload);
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [QUESTIONS_KEY] });
    },
  });
}

export function useUpdateQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      ...payload
    }: QuestionUpdate & { id: string }) => {
      const { data } = await api.put<Question>(
        apiPath(API.QUESTIONS, id),
        payload,
      );
      return data;
    },
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({ queryKey: [QUESTIONS_KEY] });
      void qc.invalidateQueries({ queryKey: [QUESTIONS_KEY, variables.id] });
    },
  });
}

export function useDeleteQuestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(apiPath(API.QUESTIONS, id));
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [QUESTIONS_KEY] });
    },
  });
}
