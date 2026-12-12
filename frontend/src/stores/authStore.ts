import { create } from "zustand";
import { apiFetch } from "@/lib/api";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  preferences: Record<string, unknown>;
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

interface AuthState {
  accessToken: string | null;
  user: AuthUser | null;
  initialized: boolean;
  setSession: (accessToken: string, user: AuthUser) => void;
  clearSession: () => void;
  initializeSession: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  accessToken: null,
  user: null,
  initialized: false,

  setSession: (accessToken, user) => set({ accessToken, user, initialized: true }),

  clearSession: () => set({ accessToken: null, user: null, initialized: true }),

  initializeSession: async () => {
    if (get().initialized) return;
    try {
      const data = await apiFetch<TokenResponse>("/auth/refresh", {
        method: "POST",
        body: JSON.stringify({}),
      });
      set({ accessToken: data.access_token, user: data.user, initialized: true });
    } catch {
      set({ accessToken: null, user: null, initialized: true });
    }
  },

  login: async (email, password) => {
    const data = await apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    set({ accessToken: data.access_token, user: data.user, initialized: true });
  },

  register: async (email, fullName, password) => {
    const data = await apiFetch<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name: fullName, password }),
    });
    set({ accessToken: data.access_token, user: data.user, initialized: true });
  },

  logout: async () => {
    const token = get().accessToken;
    try {
      await apiFetch<void>(
        "/auth/logout",
        { method: "POST", body: JSON.stringify({}) },
        token,
      );
    } finally {
      set({ accessToken: null, user: null, initialized: true });
    }
  },
}));
