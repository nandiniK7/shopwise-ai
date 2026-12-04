"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useEffect, useState, type ReactNode } from "react";

import { Toaster } from "@/components/ui/sonner";
import { ApiError } from "@/lib/api/errors";
import { listenToOtherTabs, sessionStore } from "@/lib/api/session";

/** Retry only failures that may be temporary: network errors and 5xx. */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status !== 0 && error.status < 500) return false;
  return failureCount < 2;
}

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, retry: shouldRetry, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}

/** Keeps this tab in step with sign-in/sign-out in other tabs. */
function SessionSync({ queryClient }: { queryClient: QueryClient }) {
  useEffect(() => {
    const stopListening = listenToOtherTabs();
    let previous = sessionStore.getSnapshot().status;
    const unsubscribe = sessionStore.subscribe(() => {
      const { status } = sessionStore.getSnapshot();
      // However the session ended (logout here or elsewhere, expiry), cached
      // per-user data must not outlive it.
      if (previous === "authenticated" && status === "unauthenticated") queryClient.clear();
      previous = status;
    });
    return () => {
      unsubscribe();
      stopListening();
    };
  }, [queryClient]);
  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(makeQueryClient);
  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <QueryClientProvider client={queryClient}>
        <SessionSync queryClient={queryClient} />
        {children}
        <Toaster position="top-center" richColors closeButton />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
