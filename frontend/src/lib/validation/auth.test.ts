import { describe, expect, it } from "vitest";

import { loginSchema, registerSchema } from "./auth";

const VALID = {
  name: "Asha Rao",
  email: "asha@example.com",
  password: "correct horse battery",
  confirmPassword: "correct horse battery",
};

function issues(result: {
  success: boolean;
  error?: { issues: { path: PropertyKey[]; message: string }[] };
}) {
  return Object.fromEntries((result.error?.issues ?? []).map((i) => [i.path.join("."), i.message]));
}

describe("registerSchema", () => {
  it("accepts a valid registration and trims name and email", () => {
    const result = registerSchema.safeParse({
      ...VALID,
      name: "  Asha  ",
      email: " asha@example.com ",
    });
    expect(result.success).toBe(true);
    expect(result.data).toMatchObject({ name: "Asha", email: "asha@example.com" });
  });

  it("requires every field", () => {
    const result = registerSchema.safeParse({
      name: "",
      email: "",
      password: "",
      confirmPassword: "",
    });
    expect(issues(result)).toMatchObject({
      name: "Enter your name.",
      email: "Enter your email address.",
      password: "Use at least 10 characters.",
      confirmPassword: "Confirm your password.",
    });
  });

  it.each(["not-an-email", "a@", "@example.com", "a b@example.com"])("rejects %s", (email) => {
    expect(issues(registerSchema.safeParse({ ...VALID, email })).email).toMatch(/valid email/);
  });

  it("rejects non-ASCII email addresses, like the API", () => {
    expect(
      issues(registerSchema.safeParse({ ...VALID, email: "ásha@example.com" })).email,
    ).toBeTruthy();
  });

  it.each([
    [9, false],
    [10, true],
    [128, true],
    [129, false],
  ])("password of %i characters valid: %s", (length, ok) => {
    const password = "p".repeat(length);
    const result = registerSchema.safeParse({ ...VALID, password, confirmPassword: password });
    expect(result.success).toBe(ok);
  });

  it("does not trim passwords", () => {
    const password = "  spaced out pw  ";
    const result = registerSchema.safeParse({ ...VALID, password, confirmPassword: password });
    expect(result.data?.password).toBe(password);
  });

  it("requires the confirmation to match", () => {
    const result = registerSchema.safeParse({ ...VALID, confirmPassword: "something else!" });
    expect(issues(result)).toEqual({ confirmPassword: "Passwords don't match." });
  });

  it("limits the name to 100 characters", () => {
    expect(issues(registerSchema.safeParse({ ...VALID, name: "x".repeat(101) })).name).toMatch(
      /100/,
    );
  });
});

describe("loginSchema", () => {
  it("accepts any non-empty password (strength is a registration concern)", () => {
    expect(loginSchema.safeParse({ email: "a@example.com", password: "x" }).success).toBe(true);
  });

  it("explains what is missing", () => {
    expect(issues(loginSchema.safeParse({ email: "", password: "" }))).toEqual({
      email: "Enter your email address.",
      password: "Enter your password.",
    });
  });
});
