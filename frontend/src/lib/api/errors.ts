/**
 * Errors from the API, parsed from the backend's standard envelope
 * (docs/api-specification.md §2.5):
 *   { "error": { "code", "message", "details": [{ "field", "issue" }], "request_id" } }
 */

export interface FieldIssue {
  field: string;
  issue: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: FieldIssue[];
  readonly requestId: string | null;
  readonly retryAfterSeconds: number | null;

  constructor(
    status: number,
    code: string,
    message: string,
    options: {
      details?: FieldIssue[];
      requestId?: string | null;
      retryAfterSeconds?: number | null;
    } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = options.details ?? [];
    this.requestId = options.requestId ?? null;
    this.retryAfterSeconds = options.retryAfterSeconds ?? null;
  }
}

/** Status 0: the request never got an HTTP response (offline, DNS, server down). */
export function networkError(): ApiError {
  return new ApiError(0, "network_error", "Can't reach ShopWise right now.");
}

interface Envelope {
  error?: {
    code?: unknown;
    message?: unknown;
    details?: unknown;
    request_id?: unknown;
  };
}

function parseDetails(value: unknown): FieldIssue[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (item): item is FieldIssue =>
      typeof item === "object" &&
      item !== null &&
      typeof (item as FieldIssue).field === "string" &&
      typeof (item as FieldIssue).issue === "string",
  );
}

function parseRetryAfter(response: Response): number | null {
  const raw = response.headers.get("retry-after");
  if (raw === null) return null;
  const seconds = Number.parseInt(raw, 10);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
}

/** Build an ApiError from a non-2xx response. Never throws. */
export async function toApiError(response: Response): Promise<ApiError> {
  let envelope: Envelope | null = null;
  try {
    envelope = (await response.json()) as Envelope;
  } catch {
    // Not JSON (e.g. a proxy error page): fall back to the status code.
  }
  const error = envelope?.error;
  return new ApiError(
    response.status,
    typeof error?.code === "string" ? error.code : "http_error",
    typeof error?.message === "string" ? error.message : `Request failed (${response.status}).`,
    {
      details: parseDetails(error?.details),
      requestId: typeof error?.request_id === "string" ? error.request_id : null,
      retryAfterSeconds: parseRetryAfter(response),
    },
  );
}

/** A message fit to show a person, for any thrown value. */
export function describeError(error: unknown): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Please try again.";
  switch (error.code) {
    case "network_error":
      return "Can't reach ShopWise right now. Check your connection and try again.";
    case "rate_limited":
      return error.retryAfterSeconds
        ? `Too many attempts. Please wait ${error.retryAfterSeconds} seconds and try again.`
        : "Too many attempts. Please wait a moment and try again.";
    case "service_unavailable":
      return "ShopWise is temporarily unavailable. Please try again shortly.";
    case "internal_error":
      return "Something went wrong on our side. Please try again.";
    default:
      return error.message;
  }
}
