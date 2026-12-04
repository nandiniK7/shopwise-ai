export const DEFAULT_AFTER_LOGIN = "/dashboard";

/**
 * Validate a post-login `?next=` target. Only same-site paths are allowed, so a
 * crafted link like /login?next=https://evil.example cannot turn our login page
 * into an open redirect.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return DEFAULT_AFTER_LOGIN;
  }
  // Disallow control characters and the auth pages themselves (avoid loops).
  if (/[\u0000-\u001f\u007f]/.test(raw) || /^\/(login|register)(\/|\?|$)/.test(raw)) {
    return DEFAULT_AFTER_LOGIN;
  }
  return raw;
}

export function loginPathFor(currentPath: string): string {
  return `/login?next=${encodeURIComponent(currentPath)}`;
}
