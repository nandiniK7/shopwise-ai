"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Info, OctagonAlert } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormField } from "@/components/forms/form-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useLogin } from "@/hooks/use-auth";
import { useRedirectIfAuthenticated } from "@/hooks/use-redirect-if-authenticated";
import { describeError } from "@/lib/api/errors";
import { applyApiFieldErrors } from "@/lib/forms";
import { safeNextPath } from "@/lib/navigation";
import { loginSchema, type LoginValues } from "@/lib/validation/auth";

import { PasswordInput } from "./password-input";

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const next = safeNextPath(rawNext);
  const loginMutation = useLogin();
  const [formError, setFormError] = useState<string | null>(null);
  useRedirectIfAuthenticated(next);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
    mode: "onTouched",
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const { user } = await loginMutation.mutateAsync(values);
      toast.success(user.display_name ? `Welcome back, ${user.display_name}` : "Welcome back");
      router.replace(next);
    } catch (error) {
      if (!applyApiFieldErrors(error, setError, { email: "email", password: "password" })) {
        setFormError(describeError(error));
      }
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate aria-describedby={formError ? "login-error" : undefined}>
      <FieldGroup className="gap-5">
        {rawNext && !formError ? (
          <Alert>
            <Info aria-hidden />
            <AlertDescription>Please log in to continue.</AlertDescription>
          </Alert>
        ) : null}
        {formError ? (
          <Alert variant="destructive" id="login-error" role="alert">
            <OctagonAlert aria-hidden />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <FormField id="email" label="Email" error={errors.email?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("email")}
              type="email"
              autoComplete="email"
              inputMode="email"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="you@example.com"
              className="h-11 px-3.5"
            />
          )}
        </FormField>

        <FormField id="password" label="Password" error={errors.password?.message}>
          {(control) => (
            <PasswordInput
              {...control}
              {...register("password")}
              autoComplete="current-password"
              className="h-11 px-3.5"
            />
          )}
        </FormField>

        <Button type="submit" size="xl" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null}
          {isSubmitting ? "Signing in…" : "Log in"}
          {isSubmitting ? null : <ArrowRight data-icon="inline-end" aria-hidden />}
        </Button>

        <p className="text-center text-sm text-muted-foreground">
          New to ShopWise?{" "}
          <Link
            href={rawNext ? `/register?next=${encodeURIComponent(next)}` : "/register"}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            Create an account
          </Link>
        </p>
      </FieldGroup>
    </form>
  );
}
