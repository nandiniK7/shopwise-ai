import path from "node:path";

import { expect, test } from "@playwright/test";

/**
 * Real Tesseract end to end. Run against `python -m app` on a machine with
 * Tesseract installed:  E2E_REAL_OCR=1 npm run e2e
 * Skipped (and reported as skipped) otherwise.
 */
test.skip(process.env.E2E_REAL_OCR !== "1", "needs real Tesseract: set E2E_REAL_OCR=1");

const IMAGE = path.resolve(__dirname, "../../backend/tests/fixtures/ocr/printed-arial.png");

test("a printed list is read by real Tesseract and can be saved", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Name").fill("Real OCR");
  await page.getByLabel("Email").fill(`e2e-real-ocr-${Date.now()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await page.getByLabel("Confirm password").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "My lists" }).first().click();
  await page.getByRole("button", { name: "New list" }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("Real OCR list");
  await page.getByRole("dialog").getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Real OCR list" }).click();
  await page.getByRole("link", { name: "Scan a list" }).click();
  await page.getByTestId("scan-file-input").setInputFiles(IMAGE);
  await page.getByRole("button", { name: "Scan this image" }).click();

  await expect(page.getByRole("heading", { name: "Suggested items" })).toBeVisible({
    timeout: 60_000,
  });
  await expect(page.getByLabel(/Item name for “.*salt/i)).toBeVisible();
  await page.getByRole("button", { name: /Add \d+ items? to the list/ }).click();
  await expect(page.getByRole("list", { name: "Items in Real OCR list" })).toContainText(/salt/i);
});
