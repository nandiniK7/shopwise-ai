import type { Metadata } from "next";
import { Suspense } from "react";

import { RegisterForm } from "@/components/auth/register-form";
import { PageLoader } from "@/components/feedback/states";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <>
      <div className="mb-8 space-y-2">
        <h1 className="text-3xl font-semibold">Create your account</h1>
        <p className="text-muted-foreground">Free, and it takes less than a minute.</p>
      </div>
      <Suspense fallback={<PageLoader />}>
        <RegisterForm />
      </Suspense>
    </>
  );
}
