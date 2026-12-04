import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { startSession } from "@/lib/api/session";
import { LIST_ID } from "@/test/fixtures";
import {
  callsTo,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderWithQuery,
  tokens,
} from "@/test/utils";

import { PasteTextDialog } from "./paste-text-dialog";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const PARSE = "POST /api/v1/parse";
const BULK = `POST /api/v1/lists/${LIST_ID}/items/bulk`;
const TEXT = "Aashirvaad atta 5kg\nmilk 2\nsalt\n----";

const PARSED = {
  parser_version: "rules-v1",
  items: [
    {
      raw_text: "Aashirvaad atta 5kg",
      name: "atta",
      brand: "Aashirvaad",
      quantity: "5",
      unit: "kg",
      unit_dimension: "mass",
      base_quantity: "5000",
      category_hint: "flours-grains",
      confidence: "high",
      warnings: [],
    },
    {
      raw_text: "milk 2",
      name: "milk",
      brand: null,
      quantity: null,
      unit: null,
      unit_dimension: null,
      base_quantity: null,
      category_hint: "dairy",
      confidence: "low",
      warnings: [{ code: "missing_unit", message: "Found '2' but no unit. Please choose a unit." }],
    },
    {
      raw_text: "salt",
      name: "salt",
      brand: null,
      quantity: null,
      unit: null,
      unit_dimension: null,
      base_quantity: null,
      category_hint: "spices",
      confidence: "medium",
      warnings: [
        {
          code: "missing_quantity",
          message: "No quantity found. Add one if you need a set amount.",
        },
      ],
    },
  ],
  discarded_lines: [{ raw_text: "----", reason: "no_item_name" }],
};

beforeEach(() => startSession(tokens()));

async function openAndParse(fetchRoutes: Parameters<typeof mockFetch>[0]) {
  const fetchMock = mockFetch({ [PARSE]: [jsonResponse(200, PARSED)], ...fetchRoutes });
  renderWithQuery(<PasteTextDialog listId={LIST_ID} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Paste a list" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Your list"), TEXT);
  await user.click(within(dialog).getByRole("button", { name: "Read items" }));
  await within(dialog).findByRole("heading", { name: "Review 3 suggested items" });
  return { fetchMock, user, dialog };
}

describe("PasteTextDialog", () => {
  it("parses the text and shows editable suggestions with warnings, saving nothing", async () => {
    const { fetchMock, dialog } = await openAndParse({});

    expect(JSON.parse((callsTo(fetchMock, PARSE)[0][1] as RequestInit).body as string)).toEqual({
      text: TEXT,
    });
    expect(within(dialog).getByLabelText("Item name for “Aashirvaad atta 5kg”")).toHaveValue(
      "atta",
    );
    expect(within(dialog).getByLabelText("Quantity for “Aashirvaad atta 5kg”")).toHaveValue("5");
    expect(within(dialog).getByLabelText("Unit for “Aashirvaad atta 5kg”")).toHaveValue("kg");
    expect(within(dialog).getByLabelText("Brand for “Aashirvaad atta 5kg”")).toHaveValue(
      "Aashirvaad",
    );
    // Missing information is shown, never invented.
    expect(within(dialog).getByLabelText("Quantity for “milk 2”")).toHaveValue("");
    expect(
      within(dialog).getByText("Found '2' but no unit. Please choose a unit."),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/No quantity found/)).toBeInTheDocument();
    expect(within(dialog).getByText(/“----” · no item name/)).toBeInTheDocument();
    expect(callsTo(fetchMock, BULK)).toHaveLength(0); // parsing never saves
  });

  it("saves only the confirmed rows, with the user's corrections and the original text", async () => {
    const { fetchMock, user, dialog } = await openAndParse({
      [BULK]: [jsonResponse(201, { items: [] })],
    });

    // Correct "milk 2": it meant 2 litres.
    await user.type(within(dialog).getByLabelText("Quantity for “milk 2”"), "2");
    await user.selectOptions(within(dialog).getByLabelText("Unit for “milk 2”"), "l");
    // Fix a brand and drop "salt".
    const brand = within(dialog).getByLabelText("Brand for “Aashirvaad atta 5kg”");
    await user.clear(brand);
    await user.type(brand, "Aashirvaad Select");
    await user.click(within(dialog).getByRole("checkbox", { name: "Add salt" }));
    await user.click(within(dialog).getByRole("button", { name: "Add 2 items" }));

    await vi.waitFor(() => expect(callsTo(fetchMock, BULK)).toHaveLength(1));
    expect(JSON.parse((callsTo(fetchMock, BULK)[0][1] as RequestInit).body as string)).toEqual({
      source: "text",
      items: [
        {
          raw_text: "Aashirvaad atta 5kg",
          name: "atta",
          brand: "Aashirvaad Select",
          quantity: "5",
          unit: "kg",
        },
        { raw_text: "milk 2", name: "milk", brand: null, quantity: "2", unit: "l" },
      ],
    });
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("blocks saving a row that has a quantity but no unit", async () => {
    const { fetchMock, user, dialog } = await openAndParse({});

    await user.type(within(dialog).getByLabelText("Quantity for “milk 2”"), "2");
    await user.click(within(dialog).getByRole("button", { name: "Add 3 items" }));

    expect(await within(dialog).findByText("Choose a unit.")).toBeInTheDocument();
    expect(callsTo(fetchMock, BULK)).toHaveLength(0);
  });

  it("disables saving when every row is unticked", async () => {
    const { user, dialog } = await openAndParse({});
    for (const name of ["atta", "milk", "salt"]) {
      await user.click(within(dialog).getByRole("checkbox", { name: `Add ${name}` }));
    }
    expect(within(dialog).getByRole("button", { name: "Add 0 items" })).toBeDisabled();
  });

  it("closing the dialog discards the suggestions without saving", async () => {
    const { fetchMock, user, dialog } = await openAndParse({});
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(callsTo(fetchMock, BULK)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Paste a list" }));
    expect(await screen.findByLabelText("Your list")).toHaveValue(""); // starts over
  });

  it("can go back to edit the text", async () => {
    const { user, dialog } = await openAndParse({});
    await user.click(within(dialog).getByRole("button", { name: "Edit text" }));
    expect(within(dialog).getByLabelText("Your list")).toHaveValue(TEXT);
  });

  it("shows an error when parsing fails and keeps the text", async () => {
    mockFetch({ [PARSE]: [errorResponse(429, "rate_limited", "x", [], { "Retry-After": "20" })] });
    renderWithQuery(<PasteTextDialog listId={LIST_ID} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Paste a list" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Your list"), "salt");
    await user.click(within(dialog).getByRole("button", { name: "Read items" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("wait 20 seconds");
    expect(within(dialog).getByLabelText("Your list")).toHaveValue("salt");
  });

  it("explains a failed save and keeps the review open", async () => {
    const { user, dialog } = await openAndParse({
      [BULK]: [errorResponse(422, "validation_error", "Request validation failed.")],
    });
    await user.click(within(dialog).getByRole("checkbox", { name: "Add milk" }));
    await user.click(within(dialog).getByRole("button", { name: "Add 2 items" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("couldn't be saved");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
