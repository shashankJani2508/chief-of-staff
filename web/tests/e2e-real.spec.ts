import { expect, test } from "@playwright/test";

// Real end-to-end smoke test: needs BOTH real servers running (API on :8000 with
// APP_ENV=development, DEV_LOGIN=true, FIXTURES=true, and `npm run dev` on :3000).
// Nothing is mocked. Skipped unless E2E_REAL=1.
const REAL = process.env.E2E_REAL === "1";
const BASE = process.env.E2E_BASE_URL || "http://localhost:3000";

test.describe("real servers", () => {
  test.skip(!REAL, "set E2E_REAL=1 and start both servers to run");
  test.describe.configure({ mode: "serial", timeout: 120_000 });

  test.beforeEach(async ({ page }) => {
    await page.goto(`${BASE}/login`);
    await page.getByRole("button", { name: "Continue in dev mode" }).click();
    await page.waitForURL(/\/today/);
  });

  test("Today rows open, delete and undo", async ({ page }) => {
    const rows = page.locator("[data-item-id]");
    await expect(rows.first()).toBeVisible();
    const row = rows.first();
    const id = await row.getAttribute("data-item-id");
    const toggle = row.locator("button[aria-expanded]").first();
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");

    await row.hover();
    await row.getByRole("button", { name: /^Delete / }).click();
    await expect(page.locator(`[data-item-id="${id}"]`)).toHaveCount(0);
    await expect(page.getByTestId("toast")).toContainText("Deleted");
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.locator(`[data-item-id="${id}"]`)).toHaveCount(1);
  });

  test("Find: my CV, a cited answer and the exact refusal", async ({ page }) => {
    await page.goto(`${BASE}/find`);
    const box = page.getByTestId("command-box");
    const result = page.getByTestId("command-result");

    await box.fill("my CV");
    await box.press("Enter");
    await expect(result.getByTestId("item-row").first()).toContainText("CV", { timeout: 60_000 });

    await box.fill("What is the word limit for the case write-up?");
    await box.press("Enter");
    await expect(page.getByTestId("result-answer")).toContainText("1,500", { timeout: 60_000 });

    await box.fill("What discount rate did we finally use?");
    await box.press("Enter");
    await expect(page.getByTestId("result-refusal")).toHaveText("Not found in the documents provided.", {
      timeout: 60_000,
    });
    await expect(result.getByTestId("item-row")).toHaveCount(0);
  });
});
