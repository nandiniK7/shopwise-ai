"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, OctagonAlert } from "lucide-react";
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
import { useRegister } from "@/hooks/use-auth";
import { useRedirectIfAuthenticated } from "@/hooks/use-redirect-if-authenticated";
import { ApiError, describeError } from "@/lib/api/errors";
import { applyApiFieldErrors } from "@/lib/forms";
import { safeNextPath } from "@/lib/navigation";
import { PASSWORD_MIN_LENGTH, registerSchema, type RegisterValues } from "@/lib/validation/auth";

import { PasswordInput } from "./password-input";

export function RegisterForm() {
  const router = useRouter();
  const next = safeNextPath(useSearchParams().get("next"));
  const registerMutation = useRegister();
  const [formError, setFormError] = useState<string | null>(null);
  useRedirectIfAuthenticated(next);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { name: "", email: "", password: "", confirmPassword: "" },
    mode: "onTouched",
  });

  const onSubmit = handleSubmit(async ({ name, email, password }) => {
    setFormError(null);
    try {
      const { signedIn } = await registerMutation.mutateAsync({
        email,
        password,
        display_name: name,
      });
      if (!signedIn) {
        toast.success("Account created. Please log in.");
        router.replace("/login");
        return;
      }
      toast.success(`Welcome to ShopWise, ${name}!`);
      router.replace(next);
    } catch (error) {
      if (error instanceof ApiError && error.code === "conflict") {
        setError(
          "email",
          { type: "server", message: "An account with this email already exists. Try logging in." },
          { shouldFocus: true },
        );
        return;
      }
      const mapped = applyApiFieldErrors(error, setError, {
        email: "email",
        password: "password",
        display_name: "name",
      });
      if (!mapped) setFormError(describeError(error));
    }
  });

  return (
    <form
      onSubmit={onSubmit}
      noValidate
      aria-describedby={formError ? "register-error" : undefined}
    >
      <FieldGroup className="gap-5">
        {formError ? (
          <Alert variant="destructive" id="register-error" role="alert">
            <OctagonAlert aria-hidden />
            <AlertDescription>{formError}</AlertDescription>
          </Alert>
        ) : null}

        <FormField id="name" label="Name" error={errors.name?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("name")}
              autoComplete="name"
              placeholder="Asha Rao"
              className="h-11 px-3.5"
            />
          )}
        </FormField>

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

        <FormField
          id="password"
          label="Password"
          error={errors.password?.message}
          description={`At least ${PASSWORD_MIN_LENGTH} characters. A short phrase is easy to remember and hard to guess.`}
        >
          {(control) => (
            <PasswordInput
              {...control}
              {...register("password")}
              autoComplete="new-password"
              className="h-11 px-3.5"
            />
          )}
        </FormField>

        <FormField
          id="confirmPassword"
          label="Confirm password"
          error={errors.confirmPassword?.message}
        >
          {(control) => (
            <PasswordInput
              {...control}
              {...register("confirmPassword")}
              autoComplete="new-password"
              className="h-11 px-3.5"
            />
          )}
        </FormField>

        <Button type="submit" size="xl" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <Spinner /> : null}
          {isSubmitting ? "Creating your account…" : "Create account"}
          {isSubmitting ? null : <ArrowRight data-icon="inline-end" aria-hidden />}
        </Button>

        <p className="text-center text-sm text-muted-foreground">
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            Log in
          </Link>
        </p>
      </FieldGroup>
    </form>
  );
}
