import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "correct horse battery";

async function expectNoTokensInStorage(page: Page) {
  const stored = await page.evaluate(() =>
    JSON.stringify({ ...localStorage, ...sessionStorage, cookie: document.cookie }),
  );
  expect(stored).not.toMatch(/eyJ/); // no JWT anywhere JavaScript can read
}

test("register → dashboard → reload → second tab → logout everywhere → login", async ({
  context,
  page,
}) => {
  const email = `e2e-${Date.now()}@example.com`;

  // Register (the form signs in automatically) and land on the dashboard.
  await page.goto("/register");
  await page.getByLabel("Name").fill("Asha Rao");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Asha");
  await expect(page.getByText(email)).toBeVisible(); // from GET /api/v1/auth/me
  await expectNoTokensInStorage(page);

  // The session survives a reload (silent refresh from the HttpOnly cookie).
  await page.reload();
  await expect(page.getByText(email)).toBeVisible();

  // A second tab shares the session.
  const secondTab = await context.newPage();
  await secondTab.goto("/dashboard");
  await expect(secondTab.getByText(email)).toBeVisible();

  // Logging out in one tab signs out the other.
  await page.getByRole("button", { name: /Account menu/ }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(secondTab).toHaveURL(/\/login\?next=%2Fdashboard$/);

  // Log back in.
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByText(email)).toBeVisible();
});

test("protected pages send signed-out visitors to login and back", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);
  await expect(page.getByText("Please log in to continue.")).toBeVisible();
});

test("wrong credentials show a clear error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password", { exact: true }).fill("not the password");
  await page.getByRole("button", { name: "Log in" }).click();
  // Scoped to the form: Next.js also renders a role="alert" route announcer.
  await expect(page.locator("form").getByRole("alert")).toContainText("Invalid email or password.");
});
