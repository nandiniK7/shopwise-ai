import { describe, expect, it, vi } from "vitest";

import { errorResponse, jsonResponse, mockFetch, tokens } from "@/test/utils";

import { checkImageFile, uploadForOcr } from "./ocr";
import { getAccessToken, startSession } from "./session";

function file(type: string, size: number, name = "list.jpg") {
  return new File([new Uint8Array(size)], name, { type });
}

describe("checkImageFile", () => {
  it.each(["image/jpeg", "image/png", "image/webp"])("accepts %s", (type) => {
    expect(checkImageFile(file(type, 1000))).toBeNull();
  });

  it.each(["image/gif", "application/pdf", "application/x-msdownload", ""])(
    "rejects %j",
    (type) => {
      expect(checkImageFile(file(type, 1000))).toBe("Choose a JPEG, PNG or WebP image.");
    },
  );

  it("rejects files over 5 MB and empty files", () => {
    expect(checkImageFile(file("image/png", 5 * 1024 * 1024 + 1))).toMatch(/limit is 5 MB/);
    expect(checkImageFile(file("image/png", 5 * 1024 * 1024))).toBeNull();
    expect(checkImageFile(file("image/png", 0))).toBe("That file is empty.");
  });
});

// ------------------------------------------------------------------ XHR upload
interface Sent {
  url: string;
  headers: Record<string, string>;
  body: FormData;
}

/** A scripted XMLHttpRequest: each send() answers with the next queued response. */
function installXhr(responses: { status: number; body?: unknown }[]) {
  const sent: Sent[] = [];
  class FakeXhr {
    status = 0;
    responseText = "";
    withCredentials = false;
    upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null };
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    onabort: (() => void) | null = null;
    private url = "";
    private headers: Record<string, string> = {};
    open(_method: string, url: string) {
      this.url = url;
    }
    setRequestHeader(name: string, value: string) {
      this.headers[name] = value;
    }
    getAllResponseHeaders() {
      return "content-type: application/json\r\n";
    }
    abort() {
      this.onabort?.();
    }
    send(body: FormData) {
      sent.push({ url: this.url, headers: this.headers, body });
      const next = responses.shift();
      if (!next) throw new Error("no response queued");
      queueMicrotask(() => {
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 50,
          total: 100,
        } as ProgressEvent);
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 100,
          total: 100,
        } as ProgressEvent);
        this.status = next.status;
        this.responseText = next.body === undefined ? "" : JSON.stringify(next.body);
        this.onload?.();
      });
    }
  }
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  return sent;
}

const EXTRACTION = { id: "e1", status: "succeeded" };

describe("uploadForOcr", () => {
  it("sends the file (and list id) as multipart with the bearer token and reports progress", async () => {
    startSession(tokens("jwt"));
    const sent = installXhr([{ status: 201, body: EXTRACTION }]);
    const onProgress = vi.fn();

    await expect(uploadForOcr(file("image/jpeg", 10), "list-1", { onProgress })).resolves.toEqual(
      EXTRACTION,
    );

    expect(sent[0].url).toBe("/api/v1/ocr/extractions");
    expect(sent[0].headers.Authorization).toBe("Bearer jwt");
    expect((sent[0].body.get("file") as File).name).toBe("list.jpg");
    expect(sent[0].body.get("shopping_list_id")).toBe("list-1");
    expect(onProgress).toHaveBeenLastCalledWith({ loaded: 100, total: 100 });
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    startSession(tokens("old"));
    mockFetch({ "POST /api/v1/auth/refresh": [jsonResponse(200, tokens("new"))] });
    const sent = installXhr([
      { status: 401, body: { error: { code: "unauthenticated", message: "x", details: [] } } },
      { status: 201, body: EXTRACTION },
    ]);

    await uploadForOcr(file("image/png", 10), null);

    expect(sent.map((s) => s.headers.Authorization)).toEqual(["Bearer old", "Bearer new"]);
    expect(sent[1].body.get("shopping_list_id")).toBeNull();
    expect(getAccessToken()).toBe("new");
  });

  it.each([
    [413, "payload_too_large"],
    [415, "unsupported_media_type"],
    [422, "unprocessable_image"],
    [429, "rate_limited"],
    [503, "service_unavailable"],
    [504, "ocr_timeout"],
  ])("turns a %i response into an ApiError (%s)", async (status, code) => {
    startSession(tokens());
    installXhr([{ status, body: { error: { code, message: "server says no", details: [] } } }]);
    await expect(uploadForOcr(file("image/png", 10), null)).rejects.toMatchObject({
      status,
      code,
      message: "server says no",
    });
  });

  it("does not retry when the refresh fails", async () => {
    startSession(tokens("old"));
    mockFetch({ "POST /api/v1/auth/refresh": [errorResponse(401, "invalid_refresh_token")] });
    const sent = installXhr([{ status: 401, body: { error: { code: "unauthenticated" } } }]);
    await expect(uploadForOcr(file("image/png", 10), null)).rejects.toMatchObject({ status: 401 });
    expect(sent).toHaveLength(1);
  });
});

describe("describeOcrError", () => {
  it("shows the server's specific reason for OCR failures", async () => {
    const { ApiError } = await import("./errors");
    const { describeOcrError } = await import("./ocr");
    expect(
      describeOcrError(new ApiError(503, "service_unavailable", "Tesseract is not installed.")),
    ).toBe("Tesseract is not installed.");
    expect(describeOcrError(new ApiError(0, "network_error", "x"))).toMatch(/Can't reach ShopWise/);
    expect(describeOcrError(new ApiError(500, "internal_error", "trace"))).not.toContain("trace");
  });
});
