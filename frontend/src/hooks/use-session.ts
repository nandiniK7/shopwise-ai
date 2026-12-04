"use client";

import { useEffect, useSyncExternalStore } from "react";

import { ensureSessionRestored, sessionStore, type SessionSnapshot } from "@/lib/api/session";

/** The current session. Restores it from the refresh cookie on first use. */
export function useSession(): SessionSnapshot {
  const session = useSyncExternalStore(
    sessionStore.subscribe,
    sessionStore.getSnapshot,
    sessionStore.getServerSnapshot,
  );
  useEffect(() => {
    ensureSessionRestored();
  }, []);
  return session;
}
