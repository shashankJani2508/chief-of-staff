/** Courses screenshots (mocked data) into ../docs/screenshots/courses-*.png. Run: npx playwright test courses-screenshots */
import { expect, test } from "@playwright/test";
import { mockCourses } from "./courses-mocks";

const OUT = "../docs/screenshots";
const SIZES = [
  { w: 390, h: 844 },
  { w: 1440, h: 900 },
];

for (const { w, h } of SIZES)
  for (const scheme of ["dark", "light"] as const)
    test(`courses screenshots ${w}x${h} ${scheme}`, async ({ page }) => {
      await mockCourses(page);
      await page.setViewportSize({ width: w, height: h });
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
      await page.goto("/courses");
      await expect(page.getByTestId("course-card")).toBeVisible();
      await page.waitForTimeout(500);
      await page.screenshot({ path: `${OUT}/courses-list-${w}x${h}-${scheme}.png` });
      await page.goto("/courses/1");
      const row = page.locator('[data-item-id="lec-77"]');
      await expect(row).toBeVisible();
      await page.waitForTimeout(400);
      await page.screenshot({ path: `${OUT}/courses-detail-${w}x${h}-${scheme}.png` });
      await row.locator("button[aria-expanded]").first().click();
      await expect(row.getByTestId("hand-note")).toBeVisible();
      await page.waitForTimeout(500);
      await page.screenshot({ path: `${OUT}/courses-lecture-open-${w}x${h}-${scheme}.png`, fullPage: true });
      await row.getByTestId("hand-note").scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${OUT}/courses-note-${w}x${h}-${scheme}.png` });
    });
