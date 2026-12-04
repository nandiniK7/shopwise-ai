/**
 * Form schemas for sign-up and sign-in. Rules mirror the API
 * (docs/api-specification.md §3.1-3.2) so most mistakes are caught before a
 * request is sent; the server still validates everything.
 */
import { z } from "zod";

export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;
export const NAME_MAX_LENGTH = 100;
const EMAIL_MAX_LENGTH = 254;

const email = z
  .string()
  .trim()
  .min(1, "Enter your email address.")
  .max(EMAIL_MAX_LENGTH, "That email address is too long.")
  .pipe(z.email("Enter a valid email address, like name@example.com."));

export const loginSchema = z.object({
  email,
  // Never trimmed: spaces in a password are significant.
  password: z.string().min(1, "Enter your password.").max(PASSWORD_MAX_LENGTH),
});

export const registerSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, "Enter your name.")
      .max(NAME_MAX_LENGTH, `Use at most ${NAME_MAX_LENGTH} characters.`),
    email: email.refine(
      // The API accepts only ASCII addresses (database lower-casing must match).
      // Only flags non-ASCII letters; format problems are left to the email check.
      (value) => /^[\x00-\x7f]*$/.test(value),
      "Use an email address made of standard (ASCII) characters.",
    ),
    password: z
      .string()
      .min(PASSWORD_MIN_LENGTH, `Use at least ${PASSWORD_MIN_LENGTH} characters.`)
      .max(PASSWORD_MAX_LENGTH, `Use at most ${PASSWORD_MAX_LENGTH} characters.`),
    confirmPassword: z.string().min(1, "Confirm your password."),
  })
  .refine((values) => values.password === values.confirmPassword, {
    path: ["confirmPassword"],
    message: "Passwords don't match.",
  });

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
