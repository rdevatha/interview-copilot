import { useAuthStore } from "@/stores/authStore";

/**
 * Convenience hook that re-exports auth state and actions from the Zustand
 * store so components can destructure them in a single call.
 */
export function useAuth() {
  const user = useAuthStore((s) => s.user);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const isLoading = useAuthStore((s) => s.isLoading);
  const login = useAuthStore((s) => s.login);
  const register = useAuthStore((s) => s.register);
  const logout = useAuthStore((s) => s.logout);

  return { user, isAuthenticated, isLoading, login, register, logout };
}
