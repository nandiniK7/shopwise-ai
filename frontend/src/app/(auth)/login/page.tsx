import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "@/components/auth/login-form";
import { PageLoader } from "@/components/feedback/states";

export const metadata: Metadata = { title: "Log in" };

export default function LoginPage() {
  return (
    <>
      <div className="mb-8 space-y-2">
        <h1 className="text-3xl font-semibold">Welcome back</h1>
        <p className="text-muted-foreground">Log in to pick up your lists where you left off.</p>
      </div>
      {/* The form reads ?next= (useSearchParams), which needs a Suspense boundary. */}
      <Suspense fallback={<PageLoader />}>
        <LoginForm />
      </Suspense>
    </>
  );
}
