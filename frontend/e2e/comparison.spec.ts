import { expect, test, type Page } from "@playwright/test";

/**
 * Sprint 7 journey against the real stack and the seeded DEMO catalogue:
 * list -> items -> matches -> compare offers, packs and unit prices -> shop
 * baskets -> cheapest combination -> budget -> manual choice -> reload ->
 * everything persisted -> another user cannot see it.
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

const itemCard = (page: Page, name: string) =>
  page
    .getByRole("list", { name: "Item comparisons" })
    .getByRole("listitem")
    .filter({ has: page.getByRole("heading", { name: new RegExp(`^${name} ·`, "i") }) });

const fact = (card: ReturnType<typeof itemCard>, label: string) =>
  card.getByText(label, { exact: true }).locator("xpath=following-sibling::dd[1]");

test("compare prices, choose offers, budget, reload, and keep it private", async ({
  page,
  browser,
}) => {
  await registerAndSignIn(page, "Kavya");

  // A list with four items, added by pasting text, then matched.
  await page.getByRole("link", { name: "My lists", exact: true }).click();
  await page.getByRole("button", { name: "New list" }).click();
  const create = page.getByRole("dialog", { name: "New shopping list" });
  await create.getByLabel("Name").fill("Comparison run");
  await create.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Comparison run" }).click();
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}$/);
  await page.getByRole("button", { name: "Paste a list" }).click();
  const paste = page.getByRole("dialog");
  await paste
    .getByLabel("Your list")
    .fill("Aashirvaad Atta 5 kg\nAmul Milk 2 litres\nSugar 2 kg\nRice 5 kg");
  await paste.getByRole("button", { name: "Read items" }).click();
  await paste.getByRole("button", { name: "Add 4 items" }).click();
  await expect(paste).toBeHidden();
  await page.getByRole("button", { name: "Find products" }).click();
  await expect(visibleText(page, "Found products for 4 of 4 items")).toBeVisible();

  // Compare prices.
  await page.getByRole("link", { name: "Compare prices" }).click();
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}\/compare$/);
  const compareUrl = page.url();
  await expect(page.getByRole("heading", { level: 1, name: "Compare prices" })).toBeVisible();
  const overview = page.getByRole("region", { name: "Overview" });
  await expect(overview.getByText("Your plan")).toBeVisible();
  await expect(overview.getByText("Demo price").first()).toBeVisible();
  await expect(
    visibleText(page, /Delivery fees and retailer checkout conditions/).first(),
  ).toBeVisible();

  // Pack quantities and unit prices: 2 l of milk is bought in whole packs.
  const milk = itemCard(page, "milk");
  await expect(fact(milk, "Unit price")).toContainText("/ l");
  const milkPacks = Number(await fact(milk, "Packs needed").textContent());
  expect(milkPacks).toBeGreaterThanOrEqual(1);
  await expect(fact(milk, "You get")).toContainText(/l|ml/);
  await expect(fact(milk, "Total")).toContainText("Demo price");
  const atta = itemCard(page, "atta");
  await expect(fact(atta, "Unit price")).toContainText("/ kg");
  await expect(fact(atta, "You get")).toHaveText("5 kg");
  await expect(fact(atta, "Left over")).toHaveText("none");

  // Single-shop baskets and the cheapest combination.
  const baskets = page.getByRole("region", { name: "Single-shop baskets" });
  await expect(baskets.locator("li[aria-label$='basket']")).toHaveCount(3);
  await expect(baskets.getByText("Cheapest complete basket", { exact: true })).toBeVisible();
  const combination = page.getByRole("region", { name: "Cheapest combination" });
  await expect(combination.getByText("Covers every item")).toBeVisible();
  await expect(combination.getByRole("table").getByRole("row")).toHaveCount(5); // header + 4
  await expect(combination.getByText(/Estimated product cost only/)).toBeVisible();

  // Budget: generous, then tight enough to be "near".
  const budgetPanel = page.getByRole("region", { name: "Budget" });
  await expect(budgetPanel.getByText("No budget set")).toBeVisible();
  await budgetPanel.getByLabel("Budget (₹)").fill("5000");
  await budgetPanel.getByRole("button", { name: "Save budget" }).click();
  await expect(budgetPanel.getByText("Within budget")).toBeVisible();
  await expect(budgetPanel.getByText(/remaining/)).toBeVisible();
  await budgetPanel.getByRole("button", { name: "Change budget" }).click();
  await budgetPanel.getByLabel("Budget (₹)").fill("1");
  await budgetPanel.getByRole("button", { name: "Save budget" }).click();
  await expect(budgetPanel.getByText("Over budget", { exact: true })).toBeVisible();
  await expect(budgetPanel.getByText(/over budget$/)).toBeVisible();
  await budgetPanel.getByRole("button", { name: "Change budget" }).click();
  await budgetPanel.getByLabel("Budget (₹)").fill("5000");
  await budgetPanel.getByRole("button", { name: "Save budget" }).click();
  await expect(budgetPanel.getByText("Within budget")).toBeVisible();

  // Choose a different (not the cheapest) offer for sugar.
  const sugar = itemCard(page, "sugar");
  await expect(sugar.getByText("Cheapest valid offer:")).toBeVisible();
  await sugar.getByRole("button", { name: "View alternatives for sugar" }).click();
  const choices = sugar.getByRole("table").getByRole("button", { name: /^Choose / });
  const other = choices.nth(1); // nth(0) is the cheapest offer's row
  const label = (await other.getAttribute("aria-label"))!;
  const shop = label.match(/^Choose (.+? \(demo\))/)![1]!;
  await other.click();
  await expect(sugar.getByText("Your selection:")).toBeVisible();
  await expect(fact(sugar, "Shop")).toHaveText(shop);
  await expect(sugar.getByRole("button", { name: /Use cheapest offer/ })).toBeVisible();

  // Reload: the selection and the budget come back from the server.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Compare prices" })).toBeVisible();
  const sugarAfter = itemCard(page, "sugar");
  await expect(sugarAfter.getByText("Your selection:")).toBeVisible();
  await expect(fact(sugarAfter, "Shop")).toHaveText(shop);
  await expect(
    page.getByRole("region", { name: "Budget" }).getByText("of ₹5,000.00"),
  ).toBeVisible();

  // Phone width: no horizontal page scrolling (wide tables scroll inside their card).
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { level: 1, name: "Compare prices" })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);

  // Another user cannot open the comparison.
  const otherContext = await browser.newContext();
  const intruder = await otherContext.newPage();
  await registerAndSignIn(intruder, "Imran");
  await intruder.goto(compareUrl);
  await expect(intruder.getByText("List not found")).toBeVisible();
  await otherContext.close();
});
