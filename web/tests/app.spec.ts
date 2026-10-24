import { expect, test } from "@playwright/test";
import { mockApi } from "./mocks";

test("redirects to /today when signed in, and to /login when not", async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByText("FSA case write-up")).toBeVisible();

  await page.unrouteAll();
  await mockApi(page, { "/api/auth/me": { signed_in: false, email: null, google_connected: false, scopes: [], dev_login_available: true } });
  await page.goto("/today");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("button", { name: "Continue in dev mode" })).toBeVisible();
});

test("tabs switch: bottom bar at 390px, sidebar at 1280px", async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/today");
  await expect(page.getByTestId("tabbar")).toBeVisible();
  await expect(page.getByTestId("sidebar")).toBeHidden();
  await page.getByTestId("tabbar").getByRole("link", { name: "Find" }).click();
  await expect(page).toHaveURL(/\/find$/);
  for (const a of await page.getByTestId("tabbar").getByRole("link").all()) {
    const box = await a.boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(44);
  }

  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.getByTestId("sidebar")).toBeVisible();
  await expect(page.getByTestId("tabbar")).toBeHidden();
  await page.getByTestId("sidebar").getByRole("link", { name: "Tools" }).click();
  await expect(page).toHaveURL(/\/tools$/);
});

test("row opens/closes its description; delete shows Undo and Undo restores", async ({ page }) => {
  const calls = await mockApi(page);
  await page.goto("/today");
  const row = page.locator('[data-item-id="e1"]');
  const toggle = row.locator("button[aria-expanded]");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  const box = await toggle.boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(44);
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(row.getByText("Room 2")).toBeVisible();
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");

  await row.hover();
  await row.getByRole("button", { name: "Delete Marketing lecture" }).click();
  await expect(page.locator('[data-item-id="e1"]')).toHaveCount(0);
  await expect(page.getByTestId("toast")).toContainText("Deleted");
  expect(calls.some((c) => c.url === "/api/items/e1/dismiss")).toBe(true);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.locator('[data-item-id="e1"]')).toHaveCount(1);
  await expect.poll(() => calls.some((c) => c.url === "/api/items/e1/restore")).toBe(true);
});

test("refusal renders exactly the refusal line; chips send their command", async ({ page }) => {
  const calls = await mockApi(page, {
    "/api/command": { intent: "answer", result: { type: "refusal", text: "Not found in the documents provided." } },
  });
  await page.goto("/find");
  await page.getByTestId("command-box").fill("what is the capital of mars");
  await page.keyboard.press("Enter");
  const result = page.getByTestId("command-result");
  await expect(page.getByTestId("result-refusal")).toHaveText("Not found in the documents provided.");
  await expect(result.getByTestId("item-row")).toHaveCount(0);
  expect(calls.find((c) => c.url === "/api/command")?.body).toEqual({ text: "what is the capital of mars", context: { tab: "find" } });

  await page.unrouteAll();
  const calls2 = await mockApi(page, {
    "/api/command": { intent: "clarify", result: { type: "chips", text: "Did you mean", chips: [{ label: "Find FSA files", command: "/find FSA" }, { label: "Ask about FSA", command: "/ask FSA" }] } },
  });
  await page.getByTestId("command-box").fill("FSA");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Find FSA files" }).click();
  await expect.poll(() => calls2.filter((c) => c.url === "/api/command").map((c) => (c.body as { text: string }).text)).toContain("/find FSA");
});

test("no horizontal overflow at 320, 360, 390 and 1280", async ({ page }) => {
  await mockApi(page);
  for (const width of [320, 360, 390, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    for (const path of ["/today", "/find", "/settings"]) {
      await page.goto(path);
      await page.waitForTimeout(150);
      const ok = await page.evaluate(() => document.scrollingElement!.scrollWidth <= window.innerWidth);
      expect(ok, `${path} at ${width}px`).toBe(true);
    }
  }
});

test("keyboard only: Tab reaches command box, tabs and rows; Enter toggles a row", async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/today");
  await expect(page.getByText("Marketing lecture")).toBeVisible();
  const seen = new Set<string>();
  for (let i = 0; i < 25; i++) {
    await page.keyboard.press("Tab");
    const tag = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? `${el.tagName}:${el.id || el.textContent?.trim().slice(0, 30)}` : "";
    });
    seen.add(tag);
    if (tag.startsWith("BUTTON:") && tag.includes("Marketing lecture")) break;
  }
  const list = [...seen].join("|");
  expect(list).toContain("INPUT:command-box");
  expect(list).toContain("A:Today");
  expect(list).toContain("Marketing lecture");
  await page.keyboard.press("Enter");
  await expect(page.locator('[data-item-id="e1"] button[aria-expanded]').first()).toHaveAttribute("aria-expanded", "true");
});

test("Ctrl+K and / focus the command box; focused empty box offers suggestions that run", async ({ page }) => {
  const calls = await mockApi(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/today");
  await expect(page.getByText("Marketing lecture")).toBeVisible();
  await page.locator("body").click({ position: { x: 900, y: 780 } });
  await page.keyboard.press("Control+k");
  await expect(page.getByTestId("command-box")).toBeFocused();
  await expect(page.getByTestId("command-suggestions")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("command-suggestions")).toHaveCount(0);
  await page.locator("body").click({ position: { x: 900, y: 780 } });
  await page.keyboard.press("/");
  await expect(page.getByTestId("command-box")).toBeFocused();
  await page.getByTestId("command-suggestions").getByRole("button").first().click();
  await expect.poll(() => calls.filter((c) => c.url === "/api/command").length).toBe(1);
  await expect(page.getByTestId("result-message")).toHaveText("ok");
});

test("hidden trash is not clickable until the row is hovered or focused", async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/today");
  const trash = page.getByRole("button", { name: "Delete Marketing lecture" });
  await expect(trash).toHaveCSS("pointer-events", "none");
  await page.locator('[data-item-id="e1"]').hover();
  await expect(trash).toHaveCSS("pointer-events", "auto");
});
