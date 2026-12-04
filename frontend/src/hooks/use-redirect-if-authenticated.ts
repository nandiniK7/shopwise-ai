"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useSession } from "./use-session";

/** On sign-in pages: someone already signed in goes straight to `target`. */
export function useRedirectIfAuthenticated(target: string): void {
  const { status } = useSession();
  const router = useRouter();
  useEffect(() => {
    if (status === "authenticated") router.replace(target);
  }, [status, router, target]);
}
