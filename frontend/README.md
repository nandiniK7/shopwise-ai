# ShopWise AI — Frontend

Next.js 16 (App Router, Cache Components) · React 19 · TypeScript (strict) · Tailwind CSS 4 ·
shadcn/ui (Radix) · TanStack Query · React Hook Form + Zod. See the project
[README](../README.md) and [docs](../docs/).

## Run (with the backend)

```bash
cp .env.example .env.local     # BACKEND_URL, server-side only
npm install
npm run dev                    # http://localhost:3000 (backend must run on :8000)
```

The browser only ever calls `/api/v1/*` on this origin; `next.config.ts` rewrites those
requests to FastAPI (same-origin, so the refresh cookie stays first-party and
`SameSite=Strict`).

## Checks

```bash
npm run lint          # ESLint
npm run format:check  # Prettier
npm run typecheck     # tsc --noEmit
npm test              # Vitest + React Testing Library (no backend needed)
npm run build         # production build
npm run e2e           # Playwright smoke test: needs the full stack running
```

On Windows with Smart App Control, Playwright's bundled Chromium may be blocked;
run with the installed Edge instead: `PW_CHANNEL=msedge npm run e2e`
(PowerShell: `$env:PW_CHANNEL="msedge"; npm run e2e`).

API types are generated from the backend's OpenAPI document, never edited by hand:

```bash
npm run gen:api       # backend must be running on :8000
```

## Where things live

| Path                                                          | Purpose                                                                                               |
| ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `src/app/`                                                    | Routes: `/` landing, `(auth)/login`, `(auth)/register`, `(app)/dashboard` (protected)                 |
| `src/components/ui/`                                          | shadcn/ui primitives (owned code)                                                                     |
| `src/components/{auth,layout,dashboard,feedback,forms,brand}` | App components                                                                                        |
| `src/hooks/`                                                  | `useSession`, `useCurrentUser`, `useLogin`, `useRegister`, `useLogout`                                |
| `src/lib/api/`                                                | `client.ts` fetch wrapper, `session.ts` in-memory session + refresh coordination, `auth.ts` endpoints |
| `src/lib/validation/`                                         | Zod form schemas                                                                                      |
| `src/types/api.generated.ts`                                  | Generated from OpenAPI                                                                                |

## Auth model (short)

- Access token: memory only (`src/lib/api/session.ts`), never in web storage.
- Refresh token: `HttpOnly` cookie scoped to `/api/v1/auth`; JavaScript never sees it.
- One refresh at a time: single-flight within a tab, a Web Lock across tabs, so the
  backend's token-reuse detection never fires for a legitimate user.
- A `401` triggers one refresh and one retry; if the refresh fails, the session
  ends and protected pages redirect to `/login?next=…`.
- Sign-in and sign-out are announced to other tabs (`BroadcastChannel`, no tokens).
