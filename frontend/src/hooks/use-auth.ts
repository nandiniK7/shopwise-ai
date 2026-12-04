"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchCurrentUser, login, logout, register } from "@/lib/api/auth";
import { queryKeys } from "@/lib/api/query-keys";
import { updateSessionUser } from "@/lib/api/session";
import type { LoginRequest, RegisterRequest } from "@/lib/api/types";

import { useSession } from "./use-session";

/** GET /auth/me: the signed-in user's profile (fetched only when signed in). */
export function useCurrentUser() {
  const { status } = useSession();
  return useQuery({
    queryKey: queryKeys.currentUser,
    queryFn: async ({ signal }) => {
      const user = await fetchCurrentUser(signal);
      updateSessionUser(user);
      return user;
    },
    enabled: status === "authenticated",
  });
}

export function useLogin() {
  return useMutation({ mutationFn: (input: LoginRequest) => login(input) });
}

/**
 * Create the account, then sign in with the same credentials. If the account was
 * created but signing in failed (e.g. rate limited), `signedIn` is false: the
 * account exists, so the user should be sent to log in rather than shown an error.
 */
export function useRegister() {
  return useMutation({
    mutationFn: async (input: RegisterRequest) => {
      const user = await register(input);
      try {
        await login({ email: input.email, password: input.password });
        return { user, signedIn: true };
      } catch {
        return { user, signedIn: false };
      }
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: logout,
    // Drop every cached response: the next user must not see this user's data.
    onSettled: () => queryClient.clear(),
  });
}
