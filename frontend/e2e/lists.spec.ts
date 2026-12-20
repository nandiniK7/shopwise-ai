import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

// Next.js keeps recently visited routes mounted but hidden (UI state preservation),
// so text from the previous page can still be in the DOM: assert on visible text.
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
  return email;
}

test("create a list, paste and review items, save, reload, and keep it private", async ({
  browser,
  page,
}) => {
  await registerAndSignIn(page, "Asha");

  // Create a list with a budget.
  await page.getByRole("link", { name: "My lists", exact: true }).click();
  await expect(visibleText(page, "No shopping lists yet")).toBeVisible();
  await page.getByRole("button", { name: "New list" }).click();
  const create = page.getByRole("dialog", { name: "New shopping list" });
  await create.getByLabel("Name").fill("Weekly groceries");
  await create.getByLabel(/Budget/).fill("2500");
  await create.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Weekly groceries" }).click();
  // Wait for the list's own URL: the "My lists" card has a heading with the same name.
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Weekly groceries" })).toBeVisible();
  await expect(visibleText(page, "Budget ₹2,500.00")).toBeVisible();
  const listUrl = page.url();

  // Paste text, review the suggestions, correct them, confirm.
  await page.getByRole("button", { name: "Paste a list" }).click();
  const paste = page.getByRole("dialog");
  await paste.getByLabel("Your list").fill("Aashirvaad atta 5kg\nmilk 2\nsalt\n----");
  await paste.getByRole("button", { name: "Read items" }).click();
  await expect(paste.getByRole("heading", { name: "Review 3 suggested items" })).toBeVisible();
  await expect(paste.getByLabel("Brand for “Aashirvaad atta 5kg”")).toHaveValue("Aashirvaad");
  await expect(paste.getByText("Found '2' but no unit. Please choose a unit.")).toBeVisible();
  await paste.getByLabel("Quantity for “milk 2”").fill("2");
  await paste.getByLabel("Unit for “milk 2”").selectOption("l");
  await paste.getByRole("checkbox", { name: "Add salt" }).click();
  await paste.getByRole("button", { name: "Add 2 items" }).click();
  await expect(paste).toBeHidden();

  const items = page.getByRole("list", { name: "Items in Weekly groceries" });
  await expect(items.getByRole("listitem")).toHaveCount(2);
  await expect(items.getByText("5 kg")).toBeVisible();
  await expect(items.getByText("2 l")).toBeVisible();
  await expect(items.getByText("salt")).toHaveCount(0); // unticked: never saved

  // Mark one purchased, then reload: everything persisted in PostgreSQL.
  await items.getByRole("checkbox", { name: /atta/ }).click();
  await expect(visibleText(page, "1 of 2 purchased")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Weekly groceries" })).toBeVisible();
  await expect(visibleText(page, "Budget ₹2,500.00")).toBeVisible();
  await expect(items.getByRole("listitem")).toHaveCount(2);
  await expect(items.getByRole("checkbox", { name: /atta/ })).toBeChecked();
  await expect(items.getByText("“Aashirvaad atta 5kg”")).toBeVisible(); // original line persisted
  await expect(visibleText(page, "1 of 2 purchased")).toBeVisible();

  // Another user cannot see it, even with the exact URL.
  const otherContext = await browser.newContext();
  const otherPage = await otherContext.newPage();
  await registerAndSignIn(otherPage, "Ravi");
  await otherPage.goto(listUrl);
  await expect(visibleText(otherPage, "List not found")).toBeVisible();
  await otherPage.getByRole("link", { name: "My lists", exact: true }).click();
  await expect(visibleText(otherPage, "No shopping lists yet")).toBeVisible();
  await otherContext.close();
});
