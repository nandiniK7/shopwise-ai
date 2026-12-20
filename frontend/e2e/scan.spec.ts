import path from "node:path";

import { devices, expect, test, type Page } from "@playwright/test";

/**
 * Scan workflow end to end. Against `python -m tests.e2e_server` the OCR binary
 * is a deterministic stand-in that "reads" these lines from any valid image:
 *   Aashirvad ata 5kg / tata salt 1 kg / milk 2 / TOTAL 450
 * Everything else (upload limits, image decoding, storage, saving, ownership)
 * is the real application on PostgreSQL. Against real Tesseract, set
 * E2E_REAL_OCR=1 to run scan-real-ocr.spec.ts instead.
 */
test.skip(process.env.E2E_REAL_OCR === "1", "real-OCR run: see scan-real-ocr.spec.ts");

const PASSWORD = "correct horse battery";
const IMAGE = path.resolve(__dirname, "../../backend/tests/fixtures/ocr/printed-arial.png");

const visibleText = (page: Page, text: string | RegExp) =>
  page.getByText(text).filter({ visible: true });

async function registerAndSignIn(page: Page, name: string) {
  await page.goto("/register");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(`e2e-scan-${name.toLowerCase()}-${Date.now()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

async function createList(page: Page, name: string) {
  await page.getByRole("link", { name: "My lists", exact: true }).click();
  await page.getByRole("button", { name: "New list" }).click();
  const dialog = page.getByRole("dialog", { name: "New shopping list" });
  await dialog.getByLabel("Name").fill(name);
  await dialog.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name }).click();
  // Wait for the list's own URL: the "My lists" card has a heading with the same name.
  await expect(page).toHaveURL(/\/lists\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

test("scan a list: upload, review, correct, exclude, save, reload, stay private", async ({
  browser,
  page,
}) => {
  await registerAndSignIn(page, "Asha");
  await createList(page, "Weekly groceries");
  const listUrl = page.url();

  // 1. Open the scan page from the list and upload an image.
  await page.getByRole("link", { name: "Scan a list" }).click();
  await expect(page).toHaveURL(/\/lists\/[^/]+\/scan$/);
  await expect(page.getByRole("heading", { name: "Scan a list" })).toBeVisible();
  await page.getByTestId("scan-file-input").setInputFiles(IMAGE);
  await expect(page.getByRole("img", { name: "Preview of printed-arial.png" })).toBeVisible();
  await page.getByRole("button", { name: "Scan this image" }).click();

  // 2. OCR finishes: notice, raw text with confidences, editable suggestions.
  await expect(page.getByRole("heading", { name: "Suggested items" })).toBeVisible();
  await expect(visibleText(page, /OCR results may contain errors/)).toBeVisible();
  await page.getByText(/Extracted text \(4 lines\)/).click();
  await expect(page.getByRole("list", { name: "Extracted lines" })).toContainText("milk 2");
  await expect(visibleText(page, /OCR wasn't sure about this line/)).toBeVisible();

  // 3. Correct an OCR mistake, complete a quantity, exclude the receipt total.
  await page.getByLabel("Item name for “Aashirvad ata 5kg”").fill("atta");
  await page.getByLabel("Quantity for “milk 2”").fill("2");
  await page.getByLabel("Unit for “milk 2”").selectOption("l");
  await page.getByRole("checkbox", { name: "Add total" }).click();
  await page.getByRole("button", { name: "Add 3 items to the list" }).click();

  // 4. Back on the list: only the confirmed, corrected items.
  await expect(page).toHaveURL(listUrl);
  const items = page.getByRole("list", { name: "Items in Weekly groceries" });
  await expect(items.getByRole("listitem")).toHaveCount(3);
  await expect(items.getByText("2 l")).toBeVisible();
  await expect(items.getByText("“Aashirvad ata 5kg”")).toBeVisible(); // original OCR line kept
  await expect(items.getByText(/^total$/i)).toHaveCount(0);

  // 5. Reload: persisted.
  await page.reload();
  await expect(items.getByRole("listitem")).toHaveCount(3);
  await expect(items.getByText("Atta", { exact: false }).first()).toBeVisible();

  // 6. History shows the scan, linked to the list.
  await page.getByRole("link", { name: "My scans", exact: true }).click();
  const entry = page.getByRole("link", { name: /printed-arial\.png/ });
  await expect(entry).toContainText("List: Weekly groceries");
  const scanUrl = await entry.getAttribute("href");
  expect(scanUrl).toMatch(/^\/scans\//);

  // 7. Another user cannot open it, and sees no history.
  const other = await browser.newContext();
  const otherPage = await other.newPage();
  await registerAndSignIn(otherPage, "Ravi");
  await otherPage.goto(scanUrl!);
  await expect(visibleText(otherPage, "Scan not found")).toBeVisible();
  await otherPage.goto("/scans");
  await expect(visibleText(otherPage, "No scans yet")).toBeVisible();
  await other.close();
});

test("a file that only pretends to be a JPEG is rejected by the server", async ({ page }) => {
  await registerAndSignIn(page, "Mira");
  await createList(page, "Spoof test");
  await page.getByRole("link", { name: "Scan a list" }).click();
  // Right name and MIME type, wrong content: the client lets it through, the server decodes it.
  await page.getByTestId("scan-file-input").setInputFiles({
    name: "list.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("MZ this is really an executable, not a photo"),
  });
  await page.getByRole("button", { name: "Scan this image" }).click();
  // Scoped: Next.js also renders a role="alert" route announcer.
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "not a JPEG, PNG or WebP image",
  );
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

// iPhone 13 screen, touch and user agent, rendered by the project's Chromium.
const phone = { ...devices["iPhone 13"] } as Partial<(typeof devices)["iPhone 13"]>;
delete phone.defaultBrowserType; // a describe block cannot switch browsers

test.describe("on a phone", () => {
  test.use(phone);

  test("the scan page fits the screen", async ({ page }) => {
    await registerAndSignIn(page, "Phone");
    await createList(page, "Phone list");
    await page.getByRole("link", { name: "Scan a list" }).click();
    await expect(page.getByRole("button", { name: /Choose a photo of your list/ })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
