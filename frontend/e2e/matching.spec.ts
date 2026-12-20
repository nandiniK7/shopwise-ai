import { expect, test, type Page } from "@playwright/test";

/**
 * Sprint 6 definition of done, against the real stack and the seeded DEMO
 * catalogue: register -> create list -> add items -> ranked matches -> inspect
 * alternatives -> select products -> reload -> selections persisted.
 */

const PASSWORD = "correct horse battery";

const visibleText = (page: Page, text: string | RegExp) =>
  page.getByText(text).filter({ visible: true });

async function registerAndSignIn(page: Page, name: string) {
  const email = `e2e-${name.toLowerCase()}-${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

test("match a list to catalogue products, choose offers, and keep them after reload", async ({
  page,
}) => {
  await registerAndSignIn(page, "Meera");

  // Create a list and add items by pasting text.
  await page.getByRole("link", { name: "My lists", exact: true }).click();
  await page.getByRole("button", { name: "New list" }).click();
  const create = page.getByRole("dialog", { name: "New shopping list" });
  await create.getByLabel("Name").fill("Matching run");
  await create.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Matching run" }).click();
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Matching run" })).toBeVisible();

  await page.getByRole("button", { name: "Paste a list" }).click();
  const paste = page.getByRole("dialog");
  await paste.getByLabel("Your list").fill("Ashirvad ata 5kg\nmilk 1 litre\nunicorn dust 1kg");
  await paste.getByRole("button", { name: "Read items" }).click();
  await paste.getByRole("button", { name: "Add 3 items" }).click();
  await expect(paste).toBeHidden();
  const items = page.getByRole("list", { name: "Items in Matching run" });
  await expect(items.getByRole("listitem")).toHaveCount(3);

  // Ranked matches from the real API.
  await page.getByRole("button", { name: "Find products" }).click();
  await expect(visibleText(page, "Found products for 2 of 3 items")).toBeVisible();
  const milkRow = items.getByRole("listitem").filter({ hasText: "milk" });
  await expect(milkRow.getByText("Best match:")).toBeVisible();
  await expect(milkRow.getByText(/Milk 1 l$/)).toBeVisible();
  await expect(milkRow.getByText("Demo price")).toBeVisible();
  const unknownRow = items.getByRole("listitem").filter({ hasText: "unicorn dust" });
  await expect(unknownRow.getByText("No matching product found")).toBeVisible();
  // The misspelt atta line keeps its original text and finds Aashirvaad atta.
  const attaRow = items.getByRole("listitem").filter({ hasText: "Ashirvad ata 5kg" });
  await expect(attaRow.getByText(/Aashirvaad Shudh Chakki Atta 5 kg/)).toBeVisible();

  // Inspect the milk matches: explanation and alternatives, then choose an offer.
  await milkRow.getByRole("button", { name: "Compare & choose for milk" }).click();
  let dialog = page.getByRole("dialog");
  const best = dialog.getByRole("region", { name: "Best matches" });
  await expect(best.getByRole("article")).toHaveCount(3);
  await best.getByText("Why this match?").first().click();
  await expect(best.getByText("Both measured by volume").first()).toBeVisible();
  await expect(best.getByText(/Pack 1 l equals requested 1 l/).first()).toBeVisible();
  const firstMatch = best.getByRole("article").first();
  const productName = (await firstMatch.getByRole("link").textContent())!.trim();
  const selectButton = firstMatch.getByRole("button", { name: /^Select / }).first();
  const selectLabel = (await selectButton.getAttribute("aria-label"))!;
  const provider = selectLabel.replace(/^Select /, "").replace(/ at [\d.]+$/, "");
  await selectButton.click();
  await expect(dialog).toBeHidden();
  await expect(milkRow.getByText("Selected:")).toBeAttached();
  await expect(milkRow.getByText(productName, { exact: false })).toBeVisible();
  await expect(milkRow.getByText(`at ${provider}`)).toBeVisible();

  // Manual selection for the item nothing matched.
  await unknownRow.getByRole("button", { name: "Search catalogue for unicorn dust" }).click();
  dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/Nothing in the catalogue resembles this item/)).toBeVisible();
  await dialog.getByRole("searchbox", { name: "Search the catalogue" }).fill("sugar");
  await dialog.getByRole("button", { name: "Search", exact: true }).click();
  await dialog.getByRole("button", { name: "Use Sugar 1 kg" }).click();
  const picks = dialog.getByRole("region", { name: "Your picks" });
  await expect(picks.getByText("Sugar", { exact: true })).toBeVisible();
  await picks
    .getByRole("button", { name: /^Select / })
    .first()
    .click();
  await expect(dialog).toBeHidden();
  await expect(unknownRow.getByText(/Sugar 1 kg/)).toBeVisible();

  // Reload: selections and matches come back from the server.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Matching run" })).toBeVisible();
  const reloaded = page.getByRole("list", { name: "Items in Matching run" });
  const milkAfter = reloaded.getByRole("listitem").filter({ hasText: "milk" });
  await expect(milkAfter.getByText(`at ${provider}`)).toBeVisible();
  await expect(milkAfter.getByText("Demo price")).toBeVisible();
  const unknownAfter = reloaded.getByRole("listitem").filter({ hasText: "unicorn dust" });
  await expect(unknownAfter.getByText(/Sugar 1 kg/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh matches" })).toBeVisible();
  // The user's original text is untouched.
  await expect(reloaded.getByText("“Ashirvad ata 5kg”")).toBeVisible();
});

test("search the demo catalogue with a misspelling and open a product", async ({ page }) => {
  await registerAndSignIn(page, "Ravi");
  await page.getByRole("link", { name: "Products", exact: true }).click();
  await expect(page).toHaveURL(/\/products$/);
  await expect(visibleText(page, /the shops are fictional/i)).toBeVisible();

  await page.getByRole("searchbox", { name: "Search products" }).fill("ashirvad ata");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/\/products\?q=ashirvad\+ata$/);
  // Wait for the new results (the previous page stays visible while fetching).
  await expect(visibleText(page, /products? for “ashirvad ata”/)).toBeVisible();
  const results = page.getByRole("region", { name: "Search results" });
  const cards = results.getByRole("listitem");
  await expect(cards.first()).toContainText("Aashirvaad Shudh Chakki Atta");
  const count = await cards.count();
  for (let i = 0; i < count; i++) await expect(cards.nth(i).getByText("Demo price")).toBeVisible();

  await cards.first().getByRole("link").click();
  await expect(page).toHaveURL(/\/products\/[0-9a-f-]{36}$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Aashirvaad Shudh Chakki Atta" }),
  ).toBeVisible();
  const table = page.getByRole("table", { name: /Offers for/ });
  await expect(table.getByText("Demo price").first()).toBeVisible();
  await expect(table.getByText(/\(demo\)/).first()).toBeVisible();
});
