"use client";

import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, type ReactNode } from "react";

import { ErrorState, PageLoader } from "@/components/feedback/states";
import { useSession } from "@/hooks/use-session";
import { describeError } from "@/lib/api/errors";
import { retrySessionRestore } from "@/lib/api/session";
import { loginPathFor } from "@/lib/navigation";

/**
 * Gate for signed-in pages. The decision is made in the browser because the
 * session lives there: the refresh cookie is scoped to /api/v1/auth, so page
 * requests never carry it. Protected data is still enforced by the API, which
 * answers 401 without a valid access token; this gate only decides what to show.
 */
function RedirectToLogin() {
  const router = useRouter();
  const pathname = usePathname();
  useEffect(() => {
    router.replace(loginPathFor(pathname));
  }, [router, pathname]);
  return null;
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession();

  if (session.status === "authenticated") return <>{children}</>;
  if (session.status === "error") {
    return (
      <div className="mx-auto w-full max-w-md flex-1 px-4 py-16">
        <ErrorState
          title="We couldn't restore your session"
          message={describeError(session.error)}
          onRetry={retrySessionRestore}
        />
      </div>
    );
  }
  return (
    <>
      {session.status === "unauthenticated" ? (
        // Reads the pathname (request-time data on dynamic routes): own boundary.
        <Suspense fallback={null}>
          <RedirectToLogin />
        </Suspense>
      ) : null}
      <PageLoader
        label={session.status === "loading" ? "Restoring your session…" : "Redirecting to log in…"}
      />
    </>
  );
}
