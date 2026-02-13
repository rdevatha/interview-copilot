import { create } from "zustand";
import {
  signIn,
  signOut,
  fetchAuthSession,
  getCurrentUser,
} from "aws-amplify/auth";
import type { User } from "@/types/api";
import api from "@/lib/api";
import { API } from "@/lib/constants";

export interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;

  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    name: string,
    orgName?: string,
  ) => Promise<void>;
  logout: () => Promise<void>;
  checkAuth: () => Promise<void>;
}

async function fetchProfile(): Promise<User> {
  const { data } = await api.get<User>(API.USERS.ME);
  return data;
}

export const useAuthStore = create<AuthState>()((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,

  login: async (email, password) => {
    set({ isLoading: true });
    try {
      // Sign out any existing session first to avoid
      // UserAlreadyAuthenticatedException from Amplify v6.
      try {
        await signOut();
      } catch {
        // Ignore — no previous session.
      }

      const result = await signIn({ username: email, password });
      const signInStep = (result as { nextStep?: { signInStep?: string } })
        .nextStep?.signInStep;
      if (signInStep && signInStep !== "DONE") {
        // Invite-only mode expects admins to create users with permanent passwords.
        await signOut().catch(() => {});
        if (signInStep === "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED") {
          throw new Error(
            "Your account requires password setup. Ask your administrator to set a permanent Cognito password.",
          );
        }
        throw new Error(`Sign-in is incomplete (${signInStep}). Contact your administrator.`);
      }
      const user = await fetchProfile();
      set({ user, isAuthenticated: true });
    } finally {
      set({ isLoading: false });
    }
  },

  register: async (email, password, name, orgName) => {
    void email;
    void password;
    void name;
    void orgName;
    throw new Error(
      "Self registration is disabled. Contact your administrator for access.",
    );
  },

  logout: async () => {
    await signOut();
    set({ user: null, isAuthenticated: false });
  },

  checkAuth: async () => {
    set({ isLoading: true });
    try {
      // First check if there's a current authenticated user in Cognito.
      await getCurrentUser();

      // Then verify we can get a valid session with tokens.
      const session = await fetchAuthSession();
      if (session.tokens?.accessToken) {
        // Try to fetch profile; if backend doesn't have the user yet,
        // still mark as authenticated (Cognito session is valid).
        try {
          const user = await fetchProfile();
          set({ user, isAuthenticated: true });
        } catch {
          // Profile fetch failed but Cognito session is valid.
          // Mark authenticated with minimal user data from token.
          const token = session.tokens!.idToken;
          const payload = token?.payload ?? {};
          set({
            user: {
              id: (payload.sub as string) ?? "",
              email: (payload.email as string) ?? "",
              name: (payload.name as string) ?? (payload.email as string) ?? "",
              org_id: "",
              role: "",
              created_at: "",
            },
            isAuthenticated: true,
          });
        }
      } else {
        set({ user: null, isAuthenticated: false });
      }
    } catch {
      // No current user in Cognito — not authenticated.
      set({ user: null, isAuthenticated: false });
    } finally {
      set({ isLoading: false });
    }
  },
}));
