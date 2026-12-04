import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { LIST_ID, detail, item } from "@/test/fixtures";
import {
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  navigation,
  nextNavigationMock,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { ListEditorView } from "./list-editor-view";

vi.mock("next/navigation", () => nextNavigationMock());
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const DETAIL = `GET /api/v1/lists/${LIST_ID}`;

beforeEach(() => {
  navigation.reset();
  navigation.params = { listId: LIST_ID };
  startSession(tokens());
});

function bodyOf(call: unknown[]) {
  return JSON.parse((call[1] as RequestInit).body as string);
}

const ATTA = item({
  id: "a1",
  name: "atta",
  brand: "Aashirvaad",
  quantity: "5",
  unit: "kg",
  raw_text: "Aashirvad ata 5kg",
  position: 0,
});
const SALT = item({ id: "s1", name: "salt", raw_text: "salt", position: 1 });

describe("ListEditorView", () => {
  it("shows the list with its items, quantities and original text", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([ATTA, SALT]))] });
    renderWithQuery(<ListEditorView />);

    expect(await screen.findByRole("heading", { name: "Weekly groceries" })).toBeInTheDocument();
    expect(screen.getByText("Budget ₹2,500.00")).toBeInTheDocument();
    const items = within(screen.getByRole("list", { name: "Items in Weekly groceries" }));
    expect(items.getByText("5 kg")).toBeInTheDocument();
    expect(items.getByText("Aashirvaad")).toBeInTheDocument();
    expect(items.getByText("“Aashirvad ata 5kg”")).toBeInTheDocument();
  });

  it("shows an empty state for a list without items", async () => {
    mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    renderWithQuery(<ListEditorView />);
    expect(await screen.findByText("This list is empty")).toBeInTheDocument();
  });

  it("shows 'not found' for someone else's (or a deleted) list", async () => {
    mockFetch({ [DETAIL]: [errorResponse(404, "not_found", "Shopping list not found.")] });
    renderWithQuery(<ListEditorView />);
    expect(await screen.findByText("List not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to my lists" })).toHaveAttribute(
      "href",
      "/lists",
    );
  });

  it("adds an item with a quantity", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [jsonResponse(200, detail([])), jsonResponse(200, detail([ATTA]))],
      [`POST /api/v1/lists/${LIST_ID}/items`]: [jsonResponse(201, ATTA)],
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Item"), "atta");
    await user.type(screen.getByLabelText("Quantity"), "5");
    await user.selectOptions(screen.getByLabelText("Unit"), "kg");
    await user.type(screen.getByLabelText("Brand (optional)"), "Aashirvaad");
    await user.click(screen.getByRole("button", { name: "Add item" }));

    expect(await screen.findByText("5 kg")).toBeInTheDocument();
    expect(bodyOf(callsTo(fetchMock, `POST /api/v1/lists/${LIST_ID}/items`)[0])).toEqual({
      name: "atta",
      brand: "Aashirvaad",
      quantity: "5",
      unit: "kg",
    });
    expect(screen.getByLabelText("Item")).toHaveValue(""); // cleared for the next item
  });

  it("does not send an item with a quantity but no unit", async () => {
    const fetchMock = mockFetch({ [DETAIL]: [jsonResponse(200, detail([]))] });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Item"), "milk");
    await user.type(screen.getByLabelText("Quantity"), "2");
    await user.click(screen.getByRole("button", { name: "Add item" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a unit.");
    expect(callsTo(fetchMock, `POST /api/v1/lists/${LIST_ID}/items`)).toHaveLength(0);
  });

  it("marks an item purchased immediately (optimistic) and saves it", async () => {
    let resolvePatch!: (response: Response) => void;
    const fetchMock = mockFetch({
      [DETAIL]: [
        jsonResponse(200, detail([ATTA, SALT])),
        jsonResponse(200, detail([{ ...ATTA, is_completed: true }, SALT])),
      ],
      "PATCH /api/v1/items/a1": () => new Promise<Response>((resolve) => (resolvePatch = resolve)),
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    const checkbox = await screen.findByRole("checkbox", { name: /atta/ });
    await user.click(checkbox);

    expect(checkbox).toBeChecked(); // before the server answered
    expect(screen.getByText("1 of 2 purchased")).toBeInTheDocument();
    expect(bodyOf(callsTo(fetchMock, "PATCH /api/v1/items/a1")[0])).toEqual({ is_completed: true });
    resolvePatch(jsonResponse(200, { ...ATTA, is_completed: true }));
  });

  it("rolls back the checkbox if saving fails", async () => {
    mockFetch({
      [DETAIL]: [jsonResponse(200, detail([ATTA])), jsonResponse(200, detail([ATTA]))],
      "PATCH /api/v1/items/a1": [errorResponse(503, "service_unavailable")],
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    const checkbox = await screen.findByRole("checkbox", { name: /atta/ });
    await user.click(checkbox);
    await vi.waitFor(() => expect(checkbox).not.toBeChecked());
  });

  it("can unmark a purchased item", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [
        jsonResponse(200, detail([{ ...ATTA, is_completed: true }])),
        jsonResponse(200, detail([ATTA])),
      ],
      "PATCH /api/v1/items/a1": [jsonResponse(200, ATTA)],
    });
    renderWithQuery(<ListEditorView />);
    await userEvent.setup().click(await screen.findByRole("checkbox", { name: /atta/ }));
    await vi.waitFor(() =>
      expect(bodyOf(callsTo(fetchMock, "PATCH /api/v1/items/a1")[0])).toEqual({
        is_completed: false,
      }),
    );
  });

  it("reorders an item down by one position", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [
        jsonResponse(200, detail([ATTA, SALT])),
        jsonResponse(
          200,
          detail([
            { ...SALT, position: 0 },
            { ...ATTA, position: 1 },
          ]),
        ),
      ],
      "PATCH /api/v1/items/a1": [jsonResponse(200, { ...ATTA, position: 1 })],
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    expect(await screen.findByRole("button", { name: "Move atta up" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Move atta down" }));

    expect(bodyOf(callsTo(fetchMock, "PATCH /api/v1/items/a1")[0])).toEqual({ position: 1 });
    const rows = within(screen.getByRole("list", { name: /Items in/ })).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("salt");
  });

  it("edits an item without ever sending raw_text", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [
        jsonResponse(200, detail([ATTA])),
        jsonResponse(200, detail([{ ...ATTA, quantity: "10" }])),
      ],
      "PATCH /api/v1/items/a1": [jsonResponse(200, { ...ATTA, quantity: "10" })],
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Edit atta" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit item" });
    expect(dialog).toHaveTextContent("Aashirvad ata 5kg"); // original shown, read-only
    const quantity = within(dialog).getByLabelText("Quantity");
    await user.clear(quantity);
    await user.type(quantity, "10");
    await user.click(within(dialog).getByRole("button", { name: "Save item" }));

    expect(await screen.findByText("10 kg")).toBeInTheDocument();
    const body = bodyOf(callsTo(fetchMock, "PATCH /api/v1/items/a1")[0]);
    expect(body).toEqual({ name: "atta", brand: "Aashirvaad", quantity: "10", unit: "kg" });
    expect(body).not.toHaveProperty("raw_text");
  });

  it("deletes an item", async () => {
    const fetchMock = mockFetch({
      [DETAIL]: [jsonResponse(200, detail([ATTA, SALT])), jsonResponse(200, detail([SALT]))],
      "DELETE /api/v1/items/a1": [new Response(null, { status: 204 })],
    });
    renderWithQuery(<ListEditorView />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Delete atta" }));

    await vi.waitFor(() => expect(screen.queryByText("Aashirvaad")).not.toBeInTheDocument());
    expect(callsTo(fetchMock, "DELETE /api/v1/items/a1")).toHaveLength(1);
  });

  it("deletes the whole list after confirmation and returns to My lists", async () => {
    mockFetch({
      [DETAIL]: [jsonResponse(200, detail([ATTA]))],
      [`DELETE /api/v1/lists/${LIST_ID}`]: [new Response(null, { status: 204 })],
    });
    renderWithQuery(<ListEditorView />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete" }));
    await user.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Delete list" }),
    );
    await vi.waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/lists"));
  });
});
