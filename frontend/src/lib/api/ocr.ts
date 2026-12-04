/** /api/v1/ocr/extractions (docs/api-specification.md §7). */
import { API_BASE, apiFetch } from "./client";
import { ApiError, describeError, networkError, toApiError } from "./errors";
import { clearSession, getAccessToken, refreshSession } from "./session";
import type { OcrExtraction, OcrExtractionSummary, Page } from "./types";

export const OCR_MAX_BYTES = 5 * 1024 * 1024;
export const OCR_ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const OCR_PAGE_SIZE = 20;

export function fetchExtractions(
  offset = 0,
  shoppingListId?: string,
  signal?: AbortSignal,
): Promise<Page<OcrExtractionSummary>> {
  const query = new URLSearchParams({ limit: String(OCR_PAGE_SIZE), offset: String(offset) });
  if (shoppingListId) query.set("shopping_list_id", shoppingListId);
  return apiFetch(`/ocr/extractions?${query}`, { signal });
}

export function fetchExtraction(extractionId: string, signal?: AbortSignal) {
  return apiFetch<OcrExtraction>(`/ocr/extractions/${encodeURIComponent(extractionId)}`, {
    signal,
  });
}

export interface UploadProgress {
  loaded: number;
  total: number;
}

interface XhrResult {
  status: number;
  body: string;
  headers: Headers;
}

function sendXhr(
  form: FormData,
  token: string | null,
  onProgress?: (progress: UploadProgress) => void,
  signal?: AbortSignal,
): Promise<XhrResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/ocr/extractions`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.({ loaded: event.loaded, total: event.total });
    };
    xhr.onload = () => {
      const headers = new Headers();
      for (const line of xhr
        .getAllResponseHeaders()
        .trim()
        .split(/[\r\n]+/)) {
        const separator = line.indexOf(":");
        if (separator > 0)
          headers.set(line.slice(0, separator).trim(), line.slice(separator + 1).trim());
      }
      resolve({ status: xhr.status, body: xhr.responseText, headers });
    };
    xhr.onerror = () => reject(networkError());
    xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));
    signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(form); // the browser sets the multipart boundary itself
  });
}

/**
 * Upload an image for OCR. Uses XMLHttpRequest (fetch has no upload progress)
 * with the same rules as apiFetch: in-memory bearer token, one shared refresh
 * on 401, exactly one retry.
 */
export async function uploadForOcr(
  file: File,
  shoppingListId: string | null,
  options: { onProgress?: (progress: UploadProgress) => void; signal?: AbortSignal } = {},
): Promise<OcrExtraction> {
  const form = new FormData();
  form.append("file", file, file.name);
  if (shoppingListId) form.append("shopping_list_id", shoppingListId);

  if (getAccessToken() === null && (await refreshSession()) === "expired") {
    throw await toApiError(new Response(null, { status: 401 }));
  }
  const tokenUsed = getAccessToken();
  let result = await sendXhr(form, tokenUsed, options.onProgress, options.signal);
  if (result.status === 401) {
    const tokenChanged = getAccessToken() !== null && getAccessToken() !== tokenUsed;
    if (tokenChanged || (await refreshSession()) === "refreshed") {
      result = await sendXhr(form, getAccessToken(), options.onProgress, options.signal);
      if (result.status === 401) clearSession();
    }
  }
  const response = new Response(result.body || null, {
    status: result.status,
    headers: result.headers,
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as OcrExtraction;
}

/** Client-side checks (the server re-checks everything by decoding the image). */
export function checkImageFile(file: File): string | null {
  if (!(OCR_ACCEPTED_TYPES as readonly string[]).includes(file.type)) {
    return "Choose a JPEG, PNG or WebP image.";
  }
  if (file.size > OCR_MAX_BYTES) {
    return `That image is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is 5 MB.`;
  }
  if (file.size === 0) return "That file is empty.";
  return null;
}

/** Upload errors whose server message is specific and safe to show as-is. */
const SPECIFIC_OCR_ERRORS = new Set([
  "service_unavailable", // "Tesseract is not installed" / "OCR is busy"
  "ocr_timeout",
  "payload_too_large",
  "unsupported_media_type",
  "unprocessable_image",
  "bad_request",
]);

export function describeOcrError(error: unknown): string {
  if (error instanceof ApiError && SPECIFIC_OCR_ERRORS.has(error.code) && error.message) {
    return error.message;
  }
  return describeError(error);
}
