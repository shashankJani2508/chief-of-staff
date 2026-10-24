import { test } from "@playwright/test";
import { mockApi } from "./mocks";

for (const scheme of ["light", "dark"] as const) {
  for (const [w, h] of [
    [390, 844],
    [1280, 800],
  ]) {
    test(`screenshot /today ${w}x${h} ${scheme}`, async ({ page }) => {
      await mockApi(page);
      await page.emulateMedia({ colorScheme: scheme });
      await page.setViewportSize({ width: w, height: h });
      await page.goto("/today");
      await page.getByText("Marketing lecture").waitFor();
      await page.locator('[data-item-id="d1"] button[aria-expanded]').click();
      await page.waitForTimeout(300);
      await page.screenshot({ path: `test-results/screenshots/today-${w}x${h}-${scheme}.png` });
    });
  }
}
