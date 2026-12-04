import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { EXTRACTION_ID, extraction } from "@/test/ocr-fixtures";
import {
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ScanDetailView } from "./scan-detail-view";
import { ScansView } from "./scans-view";

vi.mock("next/navigation", () => nextNavigationMock());

const HISTORY = "GET /api/v1/ocr/extractions?limit=20&offset=0";

function summary(overrides: Record<string, unknown> = {}) {
  // History entries are extractions without lines/parsed/raw_text (API spec §7.2).
  const base: Record<string, unknown> = { ...extraction() };
  for (const key of ["lines", "parsed", "raw_text"]) delete base[key];
  return {
    ...base,
    shopping_list_name: "Weekly groceries",
    text_preview: "Aashirvad ata 5kg · milk 2 · TOTAL 450",
    suggestion_count: 3,
    ...overrides,
  };
}

beforeEach(() => {
  navigation.reset();
  startSession(tokens());
});

describe("ScansView (history)", () => {
  it("lists scans with file name, date, list, status and a text preview", async () => {
    mockFetch({
      [HISTORY]: [
        jsonResponse(200, {
          items: [
            summary(),
            summary({
              id: "f2",
              original_filename: "blurry.png",
              status: "failed",
              shopping_list_name: null,
              text_preview: "",
            }),
          ],
          total: 2,
          limit: 20,
          offset: 0,
        }),
      ],
    });
    renderWithQuery(<ScansView />);

    const first = (await screen.findByText("list.jpg")).closest("a")!;
    expect(first).toHaveAttribute("href", `/scans/${EXTRACTION_ID}`);
    expect(within(first).getByText("Read")).toBeInTheDocument();
    expect(within(first).getByText("List: Weekly groceries")).toBeInTheDocument();
    expect(within(first).getByText(/Aashirvad ata 5kg · milk 2/)).toBeInTheDocument();
    expect(within(first).getByText(/23 Nov 2026/)).toBeInTheDocument();

    const failed = screen.getByText("blurry.png").closest("a")!;
    expect(within(failed).getByText("Failed")).toBeInTheDocument();
    expect(within(failed).getByText("Not linked to a list")).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    mockFetch({ [HISTORY]: [jsonResponse(200, { items: [], total: 0, limit: 20, offset: 0 })] });
    renderWithQuery(<ScansView />);
    expect(await screen.findByText("No scans yet")).toBeInTheDocument();
  });

  it("shows an error state", async () => {
    mockFetch({ [HISTORY]: [errorResponse(500, "internal_error")] });
    renderWithQuery(<ScansView />);
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't load your scans");
  });
});

describe("ScanDetailView", () => {
  it("shows the stored text, suggestions and a way to review them into a list", async () => {
    navigation.params = { extractionId: EXTRACTION_ID };
    mockFetch({
      [`GET /api/v1/ocr/extractions/${EXTRACTION_ID}`]: [jsonResponse(200, extraction())],
      "GET /api/v1/lists?limit=24&offset=0": [
        jsonResponse(200, { items: [], total: 0, limit: 24, offset: 0 }),
      ],
    });
    renderWithQuery(<ScanDetailView />);

    expect(await screen.findByRole("heading", { name: "list.jpg" })).toBeInTheDocument();
    expect(screen.getByText("Suggestions at the time of the scan (3)")).toBeInTheDocument();
    expect(screen.getByText(/OCR results may contain errors/)).toBeInTheDocument();
    expect(screen.getByText("Exact OCR output").nextSibling).toHaveTextContent(
      "Aashirvad ata 5kg milk 2 TOTAL 450",
    );
  });

  it("treats someone else's scan as not found", async () => {
    navigation.params = { extractionId: EXTRACTION_ID };
    mockFetch({
      [`GET /api/v1/ocr/extractions/${EXTRACTION_ID}`]: [errorResponse(404, "not_found")],
    });
    renderWithQuery(<ScanDetailView />);
    expect(await screen.findByText("Scan not found")).toBeInTheDocument();
  });
});
