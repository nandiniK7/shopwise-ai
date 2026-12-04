import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

/**
 * Sprint 8 critical journey, end to end on the real stack and the seeded DEMO
 * catalogue: register -> log out -> log in -> list -> manual item -> pasted text
 * -> scan -> review/correct -> save -> match -> alternatives -> select offer ->
 * compare -> baskets -> budget -> reload -> privacy -> log out -> protected pages.
 *
 * The scan step needs the deterministic stand-in OCR of `python -m tests.e2e_server`
 * (it "reads" Aashirvad ata 5kg / tata salt 1 kg / milk 2 / TOTAL 450). With real
 * Tesseract (E2E_REAL_OCR=1) this test is skipped and scan-real-ocr.spec.ts runs.
 */
test.skip(process.env.E2E_REAL_OCR === "1", "needs the stand-in OCR of tests.e2e_server");

const PASSWORD = "correct horse battery";
const IMAGE = path.resolve(__dirname, "../../backend/tests/fixtures/ocr/printed-arial.png");

const visibleText = (page: Page, text: string | RegExp) =>
  page.getByText(text).filter({ visible: true });

test("the whole ShopWise journey, from sign-up to a budgeted, private plan", async ({
  page,
  browser,
}) => {
  test.setTimeout(120_000);
  const email = `e2e-journey-${Date.now()}@example.com`;

  // 1. Register (signs in automatically).
  await page.goto("/register");
  await page.getByLabel("Name").fill("Journey");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  // 2. Log out and log back in.
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  // 3. Create a shopping list.
  await page.getByRole("link", { name: "My lists" }).first().click();
  await page.getByRole("button", { name: "New list" }).click();
  const create = page.getByRole("dialog", { name: "New shopping list" });
  await create.getByLabel("Name").fill("Journey list");
  await create.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Journey list" }).click();
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}$/);
  const listUrl = page.url();
  const items = page.getByRole("list", { name: "Items in Journey list" });

  // 4. Add an item manually.
  await page.getByLabel("Item", { exact: true }).fill("sugar");
  await page.getByLabel("Quantity", { exact: true }).fill("2");
  await page.getByLabel("Unit", { exact: true }).selectOption("kg");
  await page.getByRole("button", { name: "Add item" }).click();
  await expect(items.getByRole("listitem")).toHaveCount(1);

  // 5. Parse pasted text.
  await page.getByRole("button", { name: "Paste a list" }).click();
  const paste = page.getByRole("dialog");
  await paste.getByLabel("Your list").fill("Amul milk 1 litre\nbasmati rice 5 kg");
  await paste.getByRole("button", { name: "Read items" }).click();
  await paste.getByRole("button", { name: "Add 2 items" }).click();
  await expect(paste).toBeHidden();
  await expect(items.getByRole("listitem")).toHaveCount(3);

  // 6-8. Scan an image, review and correct the suggestions, save.
  await page.getByRole("link", { name: "Scan a list" }).click();
  await page.getByTestId("scan-file-input").setInputFiles(IMAGE);
  await page.getByRole("button", { name: "Scan this image" }).click();
  await expect(page.getByRole("heading", { name: "Suggested items" })).toBeVisible();
  await expect(visibleText(page, /OCR results may contain errors/)).toBeVisible();
  await page.getByLabel("Item name for “Aashirvad ata 5kg”").fill("atta");
  await page.getByLabel("Brand for “Aashirvad ata 5kg”").fill("Aashirvaad");
  await page.getByRole("checkbox", { name: "Add milk" }).click(); // already on the list
  await page.getByRole("checkbox", { name: "Add total" }).click(); // receipt noise
  await page.getByRole("button", { name: "Add 2 items to the list" }).click();
  await expect(page).toHaveURL(listUrl);
  await expect(items.getByRole("listitem")).toHaveCount(5);
  await expect(items.getByText("“Aashirvad ata 5kg”")).toBeVisible(); // original line kept

  // 9. Match catalogue products.
  await page.getByRole("button", { name: "Find products" }).click();
  await expect(visibleText(page, /Found products for \d of 5 items/)).toBeVisible();

  // 10-11. Inspect alternatives and select an offer.
  const attaRow = items.getByRole("listitem").filter({ hasText: "Aashirvad ata 5kg" });
  await attaRow.getByRole("button", { name: "Compare & choose for atta" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("region", { name: "Best matches" })).toBeVisible();
  await dialog.getByText("Why this match?").first().click();
  await expect(dialog.getByText("Brand matches: Aashirvaad").first()).toBeVisible();
  await dialog
    .getByRole("region", { name: "Best matches" })
    .getByRole("button", { name: /^Select / })
    .first()
    .click();
  await expect(dialog).toBeHidden();
  await expect(attaRow.getByText("Selected:")).toBeAttached();

  // 12-13. Compare prices and the demo shops' baskets.
  await page.getByRole("link", { name: "Compare prices" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Compare prices" })).toBeVisible();
  const compareUrl = page.url();
  await expect(
    page.getByRole("region", { name: "Overview" }).getByText("Demo price").first(),
  ).toBeVisible();
  const baskets = page.getByRole("region", { name: "Single-shop baskets" });
  await expect(baskets.locator("li[aria-label$='basket']")).toHaveCount(3);
  await expect(
    page
      .getByRole("region", { name: "Cheapest combination" })
      .getByText(/Estimated product cost only/),
  ).toBeVisible();
  const atta = page
    .getByRole("list", { name: "Item comparisons" })
    .getByRole("listitem")
    .filter({ has: page.getByRole("heading", { name: /^atta ·/ }) });
  await expect(atta.getByText("Your selection:")).toBeVisible();

  // 14. Set, then update, a budget.
  const budget = page.getByRole("region", { name: "Budget" });
  await budget.getByLabel("Budget (₹)").fill("3000");
  await budget.getByRole("button", { name: "Save budget" }).click();
  await expect(budget.getByText("of ₹3,000.00")).toBeVisible();
  await budget.getByRole("button", { name: "Change budget" }).click();
  await budget.getByLabel("Budget (₹)").fill("2500");
  await budget.getByRole("button", { name: "Save budget" }).click();
  await expect(budget.getByText("of ₹2,500.00")).toBeVisible();
  await expect(
    budget.getByText(/Within budget|Near budget|Over budget|Incomplete estimate/),
  ).toBeVisible();

  // 15. Reload: budget and selection persisted.
  await page.reload();
  await expect(
    page.getByRole("region", { name: "Budget" }).getByText("of ₹2,500.00"),
  ).toBeVisible();
  await expect(atta.getByText("Your selection:")).toBeVisible();

  // 16. Another user cannot see any of it.
  const other = await browser.newContext();
  const intruder = await other.newPage();
  await intruder.goto("/register");
  await intruder.getByLabel("Name").fill("Intruder");
  await intruder.getByLabel("Email").fill(`e2e-intruder-${Date.now()}@example.com`);
  await intruder.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await intruder.getByLabel("Confirm password").fill(PASSWORD);
  await intruder.getByRole("button", { name: "Create account" }).click();
  await expect(intruder).toHaveURL(/\/dashboard$/);
  await intruder.goto(listUrl);
  await expect(visibleText(intruder, "List not found")).toBeVisible();
  await intruder.goto(compareUrl);
  await expect(visibleText(intruder, "List not found")).toBeVisible();
  await other.close();

  // 17. Log out: protected pages send you to the login page.
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto(compareUrl);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.goto("/lists");
  await expect(page).toHaveURL(/\/login\?next=%2Flists$/);
});
