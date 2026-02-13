import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import api from "@/lib/api";
import { API, apiPath } from "@/lib/constants";
import type {
  Framework,
  FrameworkCreate,
  FrameworkUpdate,
  PaginatedResponse,
} from "@/types/api";

const FRAMEWORKS_KEY = "frameworks";

export function useFrameworks() {
  return useQuery({
    queryKey: [FRAMEWORKS_KEY],
    queryFn: async () => {
      const { data } = await api.get<PaginatedResponse<Framework>>(
        API.FRAMEWORKS,
      );
      return data;
    },
  });
}

export function useFramework(id: string | undefined) {
  return useQuery({
    queryKey: [FRAMEWORKS_KEY, id],
    queryFn: async () => {
      const { data } = await api.get<Framework>(apiPath(API.FRAMEWORKS, id!));
      return data;
    },
    enabled: !!id,
  });
}

export function useCreateFramework() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: FrameworkCreate) => {
      const { data } = await api.post<Framework>(API.FRAMEWORKS, payload);
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [FRAMEWORKS_KEY] });
    },
  });
}

export function useDeleteFramework() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(apiPath(API.FRAMEWORKS, id));
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [FRAMEWORKS_KEY] });
    },
  });
}

export function useUpdateFramework() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      ...payload
    }: FrameworkUpdate & { id: string }) => {
      const { data } = await api.put<Framework>(
        apiPath(API.FRAMEWORKS, id),
        payload,
      );
      return data;
    },
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({ queryKey: [FRAMEWORKS_KEY] });
      void qc.invalidateQueries({ queryKey: [FRAMEWORKS_KEY, variables.id] });
    },
  });
}
