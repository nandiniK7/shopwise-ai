import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { attaItem, comparison, unmatchedItem } from "@/test/comparison-fixtures";

import { SmartBasketPlanner } from "./smart-basket-planner";

describe("SmartBasketPlanner", () => {
  it("recalculates the cheapest complete plan and budget when assumed fees change", async () => {
    const user = userEvent.setup();
    render(<SmartBasketPlanner comparison={comparison()} />);
    const planner = screen.getByRole("region", { name: "Smart basket planner" });
    const total = () => within(planner).getByText("Estimated total").nextElementSibling;
    expect(total()).toHaveTextContent("₹500.00");

    const sampleFee = within(planner).getByLabelText("SampleBazaar (demo)");
    await user.clear(sampleFee);
    await user.type(sampleFee, "50");
    expect(total()).toHaveTextContent("₹520.00");
    expect(within(planner).getByText(/₹480.00 left in your budget/)).toBeVisible();
    expect(within(planner).getByText(/Aashirvaad.*DemoMart/)).toBeVisible();
  });

  it("keeps a valid selection until the user explicitly relaxes the what-if constraint", async () => {
    const user = userEvent.setup();
    const selected = attaItem({ selected_offer_id: "o-big" });
    render(<SmartBasketPlanner comparison={comparison({ items: [selected] })} />);
    const planner = screen.getByRole("region", { name: "Smart basket planner" });
    const total = () => within(planner).getByText("Estimated total").nextElementSibling;
    expect(total()).toHaveTextContent("₹520.00");
    await user.click(
      within(planner).getByRole("checkbox", { name: "Keep my valid selected offers" }),
    );
    expect(total()).toHaveTextContent("₹500.00");
  });

  it("does not present totals for an unresolved item or invalid fee", async () => {
    const user = userEvent.setup();
    render(
      <SmartBasketPlanner comparison={comparison({ items: [attaItem(), unmatchedItem()] })} />,
    );
    const planner = screen.getByRole("region", { name: "Smart basket planner" });
    expect(within(planner).getByText(/Unresolved: unicorn dust/)).toBeVisible();
    expect(within(planner).queryByText("Estimated total")).not.toBeInTheDocument();

    const firstFee = within(planner).getByLabelText("DemoMart (demo)");
    await user.clear(firstFee);
    await user.type(firstFee, "-1");
    expect(firstFee).toHaveAttribute("aria-invalid", "true");
    expect(within(planner).getByText("Enter a valid delivery fee for each shop.")).toBeVisible();
  });
});
