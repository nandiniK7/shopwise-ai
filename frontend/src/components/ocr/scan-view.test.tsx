import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { uploadForOcr } from "@/lib/api/ocr";
import { startSession } from "@/lib/api/session";
import { LIST_ID, detail } from "@/test/fixtures";
import { EXTRACTION_ID, extraction } from "@/test/ocr-fixtures";
import {
  callsTo,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ScanView } from "./scan-view";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));
vi.mock("@/lib/api/ocr", async (original) => ({
  ...(await original<typeof import("@/lib/api/ocr")>()),
  uploadForOcr: vi.fn(),
}));

const DETAIL = `GET /api/v1/lists/${LIST_ID}`;
const BULK = `POST /api/v1/lists/${LIST_ID}/items/bulk`;
const upload = vi.mocked(uploadForOcr);

beforeEach(() => {
  navigation.reset();
  navigation.params = { listId: LIST_ID };
  startSession(tokens());
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: vi.fn(() => "blob:preview"),
      revokeObjectURL: vi.fn(),
    }),
  );
  upload.mockReset();
});

function image(name = "list.jpg", type = "image/jpeg", size = 2048) {
  return new File([new Uint8Array(size)], name, { type });
}

async function chooseAndScan(file = image()) {
  const user = userEvent.setup();
  await screen.findByRole("heading", { name: "Scan a list" });
  await user.upload(screen.getByTestId("scan-file-input"), file);
  await user.click(screen.getByRole("button", { name: "Scan this image" }));
  return user;
}

function bodyOf(call: unknown[]) {
  return JSON.parse((call[1] as RequestInit).body as string);
}

describe("ScanView: upload", () => {
  it("shows a preview of the chosen image before scanning", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    renderWithQuery(<ScanView />);
    const user = userEvent.setup();
    await screen.findByRole("heading", { name: "Scan a list" });

    await user.upload(screen.getByTestId("scan-file-input"), image("my list.png", "image/png"));

    expect(screen.getByRole("img", { name: "Preview of my list.png" })).toHaveAttribute(
      "src",
      "blob:preview",
    );
    expect(screen.getByRole("button", { name: "Scan this image" })).toBeEnabled();
    expect(upload).not.toHaveBeenCalled(); // nothing is sent until "Scan"
  });

  it.each([
    [image("a.gif", "image/gif"), "Choose a JPEG, PNG or WebP image."],
    [image("big.jpg", "image/jpeg", 6 * 1024 * 1024), "The limit is 5 MB"],
  ])("refuses an invalid file with a clear message", async (file, message) => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    renderWithQuery(<ScanView />);
    await screen.findByRole("heading", { name: "Scan a list" });
    // applyAccept: false lets the test bypass the picker's own type filter, like drag-and-drop.
    await userEvent
      .setup({ applyAccept: false })
      .upload(screen.getByTestId("scan-file-input"), file);

    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows upload progress, then a processing state", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    let report!: (p: { loaded: number; total: number }) => void;
    upload.mockImplementation((_file, _list, options) => {
      report = options!.onProgress!;
      return new Promise(() => {}); // never resolves: stay in the loading state
    });
    renderWithQuery(<ScanView />);
    await chooseAndScan();

    report({ loaded: 30, total: 100 });
    expect(await screen.findByText("Uploading… 30%")).toBeInTheDocument();
    report({ loaded: 100, total: 100 });
    expect(await screen.findByText("Reading the text…")).toBeInTheDocument();
    expect(upload).toHaveBeenCalledWith(expect.any(File), LIST_ID, expect.anything());
  });

  it("explains a failure and lets the user retry", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    upload
      .mockRejectedValueOnce(
        new ApiError(503, "service_unavailable", "Text recognition is unavailable."),
      )
      .mockResolvedValueOnce(extraction());
    renderWithQuery(<ScanView />);
    const user = await chooseAndScan();

    expect(await screen.findByRole("alert")).toHaveTextContent("Text recognition is unavailable.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Suggested items" })).toBeInTheDocument();
    expect(upload).toHaveBeenCalledTimes(2);
  });
});

describe("ScanView: review", () => {
  it("shows the notice, raw text with line confidences, and editable suggestions", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    upload.mockResolvedValue(extraction());
    renderWithQuery(<ScanView />);
    await chooseAndScan();

    expect(await screen.findByText(/OCR results may contain errors/)).toBeInTheDocument();
    const lines = screen.getByRole("list", { name: "Extracted lines" });
    expect(within(lines).getByText("milk 2")).toBeInTheDocument();
    expect(within(lines).getByText(/Unclear · 42%/)).toBeInTheDocument();
    expect(within(lines).getByText(/Clear · 92%/)).toBeInTheDocument();

    expect(screen.getByLabelText("Item name for “Aashirvad ata 5kg”")).toHaveValue("ata");
    expect(screen.getByLabelText("Brand for “Aashirvad ata 5kg”")).toHaveValue("Aashirvaad");
    expect(screen.getByText(/OCR wasn't sure about this line/)).toBeInTheDocument();
    expect(callsTo(mockFetch({}), BULK)).toHaveLength(0); // nothing saved automatically
  });

  it("saves only the confirmed, corrected rows as OCR items, then returns to the list", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [jsonResponse(200, detail([]))],
      [BULK]: [jsonResponse(201, { items: [] })],
    });
    upload.mockResolvedValue(extraction());
    renderWithQuery(<ScanView />);
    const user = await chooseAndScan();
    await screen.findByRole("heading", { name: "Suggested items" });

    // Fix the OCR mistake, complete "milk 2", drop the receipt total, add a missed item.
    const name = screen.getByLabelText("Item name for “Aashirvad ata 5kg”");
    await user.clear(name);
    await user.type(name, "atta");
    await user.selectOptions(screen.getByLabelText("Unit for “milk 2”"), "l");
    await user.type(screen.getByLabelText("Quantity for “milk 2”"), "2");
    await user.click(screen.getByRole("checkbox", { name: "Add total" }));
    await user.click(screen.getByRole("button", { name: "Add an item it missed" }));
    await user.type(screen.getByLabelText("Item name for new item 4"), "bread");
    await user.click(screen.getByRole("button", { name: "Add 3 items to the list" }));

    await vi.waitFor(() => expect(navigation.push).toHaveBeenCalledWith(`/lists/${LIST_ID}`));
    expect(bodyOf(callsTo(fetchMock, BULK)[0])).toEqual({
      source: "ocr",
      ocr_extraction_id: EXTRACTION_ID,
      items: [
        {
          raw_text: "Aashirvad ata 5kg",
          name: "atta",
          brand: "Aashirvaad",
          quantity: "5",
          unit: "kg",
        },
        { raw_text: "milk 2", name: "milk", brand: null, quantity: "2", unit: "l" },
        { raw_text: "bread", name: "bread", brand: null, quantity: null, unit: null },
      ],
    });
    expect(toast.success).toHaveBeenCalled();
  });

  it("blocks saving a corrected row with a quantity but no unit", async () => {
    const fetchMock = mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    upload.mockResolvedValue(extraction());
    renderWithQuery(<ScanView />);
    const user = await chooseAndScan();
    await screen.findByRole("heading", { name: "Suggested items" });

    await user.type(screen.getByLabelText("Quantity for “milk 2”"), "2");
    await user.click(screen.getByRole("button", { name: "Add 3 items to the list" }));

    expect(await screen.findByText("Choose a unit.")).toBeInTheDocument();
    expect(callsTo(fetchMock, BULK)).toHaveLength(0);
  });

  it("shows 'no text detected' and still lets the user add items manually", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    upload.mockResolvedValue(
      extraction({
        raw_text: "",
        lines: [],
        mean_confidence: null,
        parsed: { parser_version: "rules-v1", items: [], discarded_lines: [] },
        warnings: [{ code: "no_text_detected", message: "No text was found in the image." }],
      }),
    );
    renderWithQuery(<ScanView />);
    await chooseAndScan();

    expect(await screen.findByText("No text was found in the image.")).toBeInTheDocument();
    expect(screen.getByText(/You can add them yourself below/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add 0 items to the list" })).toBeDisabled();
  });

  it("reopens a stored scan from history (?extraction=)", async () => {
    navigation.searchParams = new URLSearchParams({ extraction: EXTRACTION_ID });
    mockFetch({
      [DETAIL]: [jsonResponse(200, detail([]))],
      [`GET /api/v1/ocr/extractions/${EXTRACTION_ID}`]: [jsonResponse(200, extraction())],
    });
    renderWithQuery(<ScanView />);

    expect(await screen.findByLabelText("Item name for “Aashirvad ata 5kg”")).toHaveValue("ata");
    expect(upload).not.toHaveBeenCalled();
  });
});
