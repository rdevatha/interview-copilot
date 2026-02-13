import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import api from "@/lib/api";
import { API, apiPath, planPath } from "@/lib/constants";
import type {
  Plan,
  PlanCreate,
  PlanUpdate,
  PaginatedResponse,
} from "@/types/api";

const PLANS_KEY = "plans";

export function usePlans(limit = 50) {
  return useQuery({
    queryKey: [PLANS_KEY, { limit }],
    queryFn: async () => {
      const { data } = await api.get<PaginatedResponse<Plan>>(API.PLANS, {
        params: { limit },
      });
      return data;
    },
  });
}

export function usePlan(id: string | undefined) {
  return useQuery({
    queryKey: [PLANS_KEY, id],
    queryFn: async () => {
      const { data } = await api.get<Plan>(apiPath(API.PLANS, id!));
      return data;
    },
    enabled: !!id,
  });
}

export function useCreatePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: PlanCreate) => {
      const { data } = await api.post<Plan>(API.PLANS, payload);
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [PLANS_KEY] });
    },
  });
}

export function useUpdatePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, ...payload }: PlanUpdate & { id: string }) => {
      const { data } = await api.put<Plan>(apiPath(API.PLANS, id), payload);
      return data;
    },
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({ queryKey: [PLANS_KEY] });
      void qc.invalidateQueries({ queryKey: [PLANS_KEY, variables.id] });
    },
  });
}

export function useDeletePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(apiPath(API.PLANS, id));
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [PLANS_KEY] });
    },
  });
}

export function useGenerateQuestions(planId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data } = await api.post<{ task_id: string }>(
        planPath.generateQuestions(planId),
      );
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["questions"] });
    },
  });
}
