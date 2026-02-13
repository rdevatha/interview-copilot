import { useQuery } from "@tanstack/react-query";
import api from "@/lib/api";
import { API, apiPath } from "@/lib/constants";
import type { TaskStatus } from "@/types/api";

/**
 * Polls GET /api/tasks/:id every 2 seconds until the task reaches a terminal
 * state ("completed" or "failed").
 */
export function useTaskPolling(taskId: string | null | undefined) {
  return useQuery({
    queryKey: ["task", taskId],
    queryFn: async () => {
      const { data } = await api.get<TaskStatus>(apiPath(API.TASKS, taskId!));
      return data;
    },
    enabled: !!taskId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "completed" || status === "failed") {
        return false; // stop polling
      }
      return 2_000;
    },
  });
}
