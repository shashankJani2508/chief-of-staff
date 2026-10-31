import { expect, test, type Page } from "@playwright/test";
import { PNG_1PX, mockCourses } from "./courses-mocks";

async function openLecture1(page: Page) {
  await page.goto("/courses/1");
  const row = page.locator('[data-item-id="lec-77"]');
  await row.locator("button[aria-expanded]").click();
  await expect(row.getByTestId("lecture-body")).toBeVisible();
  return row;
}

test("Courses is a primary tab in the sidebar and in the 5-item dock", async ({ page }) => {
  await mockCourses(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/today");
  const dock = page.getByTestId("tabbar").getByRole("link");
  await expect(dock).toHaveCount(5);
  await expect(dock.nth(1)).toHaveText("Courses");
  for (const a of await dock.all()) {
    const box = (await a.boundingBox())!;
    expect(box.height).toBeGreaterThanOrEqual(44);
    expect(box.width).toBeGreaterThanOrEqual(44);
  }
  await page.setViewportSize({ width: 320, height: 700 });
  for (const a of await dock.all()) expect((await a.boundingBox())!.width).toBeGreaterThanOrEqual(44);
  await dock.nth(1).click();
  await expect(page).toHaveURL(/\/courses$/);
  await expect(page.getByTestId("palette-fab")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.getByTestId("sidebar").getByRole("link", { name: "Courses" })).toHaveAttribute("aria-current", "page");
});

test("term chips: default is the term with the next lecture; switching shows its courses; card opens the course", async ({ page }) => {
  await mockCourses(page);
  await page.goto("/courses");
  await expect(page.getByRole("button", { name: "Term 2" })).toHaveAttribute("aria-pressed", "true");
  const card = page.getByTestId("course-card");
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("AI with Mihirr Sose");
  await expect(card).toContainText("Mihirr Sose");
  await expect(card).toContainText("2 lectures");
  await expect(card).toContainText("4 materials");
  await expect(card).toContainText("1 summary");
  await expect(card).toContainText("Next: Mon 2 Nov · 10:00 AM");
  await page.getByRole("button", { name: "Term 1" }).click();
  await expect(card).toContainText("Financial Statement Analysis");
  await expect(page.getByRole("link", { name: "Unsorted lectures (1)" })).toBeVisible();
  await page.getByRole("button", { name: "Term 2" }).click();
  await card.click();
  await expect(page).toHaveURL(/\/courses\/1$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("AI with Mihirr Sose");
  await expect(page.getByRole("link", { name: /on LinkedIn/ })).toHaveAttribute("href", "https://www.linkedin.com/in/example");
});

test("course page has no tab bar: Next up, Past, Course-wide, and the lecture opens in the fixed order", async ({ page }) => {
  await mockCourses(page);
  await page.goto("/courses/1");
  await expect(page.getByRole("tablist")).toHaveCount(0);
  await expect(page.getByTestId("next-up")).toContainText("Lecture 2");
  await expect(page.getByTestId("next-up")).toContainText("Upcoming");
  await expect(page.locator('[data-item-id="lec-77"]')).toContainText("Summary");
  const row = await openLecture1(page);
  const body = row.getByTestId("lecture-body");
  await expect(body).toContainText("Bring a laptop next time.");
  const groups = await body.getByTestId("lecture-group").evaluateAll((els) => els.map((e) => e.getAttribute("data-group")));
  expect(groups).toEqual(["Pre-reads", "Slides", "Post-reads", "Resources"]);
  // groups, then recording, then summary, then My notes
  const order = await body.evaluate((el) => {
    const q = (s: string) => el.querySelector(s)!;
    const pos = (n: Element) => Array.from(el.querySelectorAll("*")).indexOf(n);
    return [pos(q('[data-group="Resources"]')), pos(q('[data-testid="lecture-recording"]')), pos(q('[data-testid="summary-view"]')), pos(q('[data-testid="my-notes"]'))];
  });
  expect(order).toEqual([...order].sort((a, b) => a - b));
  await expect(body.getByRole("link", { name: /Session 1/ })).toHaveAttribute("href", "https://youtube.com/watch?v=abc");
  await expect(body.getByTestId("action-items")).toContainText("Read the attention paper");
  await expect(body.getByTestId("action-items")).toContainText("Pending");
  await expect(body.getByTestId("action-items")).toContainText("Done");
  await expect(body.getByRole("link", { name: /Open in Circleback/ })).toHaveAttribute("href", "https://circleback.ai/meetings/123");
  await expect(body.getByRole("button", { name: "Upload handwritten notes" })).toBeVisible();
  // course-wide group sits under the lectures
  await expect(page.getByRole("heading", { name: /Course-wide/ })).toBeVisible();
  await expect(page.getByText("Course outline.pdf")).toBeVisible();
});

test("markdown renderer neutralises scripts, raw HTML and javascript: links", async ({ page }) => {
  await mockCourses(page);
  const row = await openLecture1(page);
  const md = row.getByTestId("safe-markdown");
  await expect(md).toContainText("Transformers");
  await expect(md.locator("strong")).toHaveText("Transformers");
  await expect(md.locator("script")).toHaveCount(0);
  await expect(md.locator("img")).toHaveCount(0);
  await expect(md).toContainText("<script>window.pwned = 1</script>"); // shown as text, not run
  expect(await page.evaluate(() => (window as unknown as { pwned?: number }).pwned)).toBeUndefined();
  await expect(md.getByRole("link", { name: "the paper" })).toHaveAttribute("rel", /noopener/);
  await expect(md.getByRole("link", { name: "bad" })).toHaveCount(0);
  await expect(md.locator('a[href^="javascript"]')).toHaveCount(0);
});

test("unsorted: Move to lecture posts the document id to the chosen lecture", async ({ page }) => {
  const { log } = await mockCourses(page);
  await page.goto("/courses/unsorted");
  const row = page.locator('[data-item-id="sum-990"]');
  await row.locator("button[aria-expanded]").click();
  await row.locator("select").first().selectOption("1");
  await expect(row.getByRole("button", { name: "Move to lecture" })).toBeDisabled();
  await row.locator("select").nth(1).selectOption("78");
  await row.getByRole("button", { name: "Move to lecture" }).click();
  await expect.poll(() => log.find((c) => c.method === "POST" && c.path === "/api/courses/lectures/78/summary")?.body).toEqual({ document_id: 990 });
});

test("upload: downscaled JPEG base64 with the right body shape; the new note appears", async ({ page }) => {
  const { log } = await mockCourses(page);
  const row = await openLecture1(page);
  await row.getByTestId("note-gallery").setInputFiles({ name: "p.png", mimeType: "image/png", buffer: PNG_1PX });
  await expect.poll(() => log.filter((c) => c.path === "/api/courses/lectures/77/notes").length).toBe(1);
  const body = log.find((c) => c.path === "/api/courses/lectures/77/notes")!.body as Record<string, unknown>;
  expect(Object.keys(body).sort()).toEqual(["ai_consent", "image_b64", "label", "mime"]);
  expect(body.mime).toBe("image/jpeg");
  expect(body.ai_consent).toBe(false);
  expect(body.label).toBeNull();
  const bytes = Buffer.from(body.image_b64 as string, "base64");
  expect(bytes.subarray(0, 3).toString("hex")).toBe("ffd8ff"); // JPEG magic
  await expect(row.getByTestId("hand-note")).toHaveCount(2);
});

test("upload: 409 consent_required shows the notice, a required checkbox, then retries with ai_consent true", async ({ page }) => {
  const { log } = await mockCourses(page, {
    notePost: (n) => (n === 1 ? [409, { detail: "consent_required" }] : [200, { ...(JSON.parse("{}") as object), id: 5000, lecture_id: 77, label: "Notes · retried", created_at: "2026-10-28T09:12:00Z", image_url: "/api/courses/notes/1203/image", blocks: [{ type: "text", text: "retried ok", style: "normal" }], edited: false, ai: null, dismiss_url: null }]),
  });
  const row = await openLecture1(page);
  await row.getByTestId("note-gallery").setInputFiles({ name: "p.png", mimeType: "image/png", buffer: PNG_1PX });
  const notice = row.getByTestId("consent-notice");
  await expect(notice).toContainText("Free Gemini keys: Google may use what you send to improve its products. Only upload notes you are fine sharing.");
  const send = notice.getByRole("button", { name: "Send and transcribe" });
  await expect(send).toBeDisabled();
  await notice.getByRole("checkbox").check();
  await send.click();
  await expect(row.getByText("retried ok")).toBeVisible();
  const posts = log.filter((c) => c.path === "/api/courses/lectures/77/notes");
  expect(posts.map((p) => (p.body as { ai_consent: boolean }).ai_consent)).toEqual([false, true]);
});

test("upload: 415 and 502 show calm messages with Retry", async ({ page }) => {
  await mockCourses(page, { notePost: (n) => (n === 1 ? [415, { detail: "bad type" }] : n === 2 ? [502, { detail: "upstream" }] : [413, { detail: "big" }]) });
  const row = await openLecture1(page);
  await row.getByTestId("note-gallery").setInputFiles({ name: "p.png", mimeType: "image/png", buffer: PNG_1PX });
  await expect(row.getByTestId("note-error")).toContainText("not supported");
  await row.getByRole("button", { name: "Retry" }).click();
  await expect(row.getByTestId("note-error")).toContainText("not available right now");
  await row.getByRole("button", { name: "Retry" }).click();
  await expect(row.getByTestId("note-error")).toContainText("too large");
});

test("note view: original image with alt text beside the transcription; every block type renders; unknown block does not crash", async ({ page }) => {
  await mockCourses(page);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const row = await openLecture1(page);
  const note = row.getByTestId("hand-note");
  const img = note.getByRole("img", { name: /Original handwritten notes/ });
  await expect(img).toHaveAttribute("src", "/api/courses/notes/1203/image");
  const blocks = note.getByTestId("note-blocks");
  await expect(blocks.locator('[data-block="text"][data-style="heading"]')).toHaveText("Week 3 recap");
  await expect(blocks.locator('[data-style="underlined"]')).toHaveClass(/underline/);
  await expect(blocks.locator('[data-style="struck"]')).toHaveClass(/line-through/);
  await expect(blocks.locator('[data-block="bullet"]')).toHaveCount(2);
  const pad = await blocks.locator('[data-block="bullet"]').nth(1).evaluate((e) => (e as HTMLElement).style.paddingLeft);
  expect(pad).toBe("40px");
  const boxes = blocks.getByRole("checkbox");
  await expect(boxes).toHaveCount(2);
  await expect(boxes.nth(0)).toHaveAttribute("aria-checked", "true");
  await expect(boxes.nth(0)).toContainText("☑");
  await expect(boxes.nth(1)).toHaveAttribute("aria-checked", "false");
  await expect(boxes.nth(1)).toContainText("☐");
  await expect(blocks.locator('[data-block="box"]')).toContainText("Boxed callout");
  await expect(blocks.locator('[data-block="table"] td')).toHaveText(["Metric", "Value", "ROE", "18%"]);
  const tree = blocks.locator('[data-block="tree"]');
  await expect(tree).toContainText("Strategy");
  await expect(tree).toContainText("├─");
  await expect(tree).toContainText("└─");
  await expect(tree).toContainText("Scale");
  const dg = blocks.locator('[data-block="diagram"]');
  await expect(dg).toContainText("Demand");
  await expect(dg).toContainText("Arrows");
  await expect(dg).toContainText("Demand → Price (drives)");
  await expect(dg.locator("svg")).toHaveCount(0);
  await expect(blocks.locator('[data-block="drawing"]')).toHaveText("[drawing: a curve going up]");
  await expect(blocks.locator('[data-block="unsupported"]')).toHaveText("Unsupported block");
  await expect(blocks.getByTestId("uncertain-mark")).toHaveCount(1);
  await expect(note).toContainText("Check against your original");
  // enlarge the original
  await note.getByRole("button", { name: "Enlarge original photo" }).click();
  await expect(page.getByRole("dialog", { name: "Original photo" }).getByRole("img")).toHaveAttribute("alt", /enlarged/);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("edit mode: change text, toggle a checkbox, delete a block, Save PATCHes {blocks}; Cancel restores", async ({ page }) => {
  const { log } = await mockCourses(page);
  const row = await openLecture1(page);
  const note = row.getByTestId("hand-note");
  await note.getByRole("button", { name: "Edit", exact: true }).click();
  await note.getByLabel("Bullet").first().fill("Changed bullet");
  await note.getByRole("checkbox", { name: "Open task" }).click();
  await note.getByRole("button", { name: "Delete block 3" }).click(); // the struck text
  await note.getByRole("button", { name: "Cancel" }).click();
  await expect(note.getByText("Top bullet")).toBeVisible();
  await expect(note.getByText("Struck idea")).toBeVisible();

  await note.getByRole("button", { name: "Edit", exact: true }).click();
  await note.getByLabel("Bullet").first().fill("Changed bullet");
  await note.getByRole("checkbox", { name: "Open task" }).click();
  await note.getByRole("button", { name: "Delete block 3" }).click();
  await note.getByRole("button", { name: "Save" }).click();
  await expect(note.getByText("Changed bullet")).toBeVisible();
  await expect(note.getByText("Edited")).toBeVisible();
  const patch = log.find((c) => c.method === "PATCH" && c.path === "/api/courses/notes/1203")!;
  const blocks = (patch.body as { blocks: { type: string; text?: string; checked?: boolean }[] }).blocks;
  expect(Object.keys(patch.body as object)).toEqual(["blocks"]);
  expect(blocks).toHaveLength(13);
  expect(blocks.find((b) => b.text === "Changed bullet")).toBeTruthy();
  expect(blocks.find((b) => b.text === "Open task")?.checked).toBe(true);
  expect(blocks.some((b) => b.text === "Struck idea")).toBe(false);
});

test("note delete uses dismiss_url and Undo restores it", async ({ page }) => {
  const { calls } = await mockCourses(page);
  const row = await openLecture1(page);
  await row.getByRole("button", { name: /Delete Notes · Wed 28 Oct/ }).click();
  await expect(row.getByTestId("hand-note")).toHaveCount(0);
  expect(calls.some((c) => c.url === "/api/documents/1203/dismiss")).toBe(true);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(row.getByTestId("hand-note")).toHaveCount(1);
  await expect.poll(() => calls.some((c) => c.url === "/api/documents/1203/restore")).toBe(true);
});

test("keyboard only: reach a course card, open it, open a lecture with Enter, reach Upload", async ({ page }) => {
  await mockCourses(page);
  await page.goto("/courses");
  const card = page.getByTestId("course-card");
  await card.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/courses\/1$/);
  const toggle = page.locator('[data-item-id="lec-77"] button[aria-expanded]').first();
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  const upload = page.getByRole("button", { name: "Upload handwritten notes" });
  await upload.focus();
  await expect(upload).toBeFocused();
});

for (const w of [320, 360, 390, 768, 1280]) {
  test(`no horizontal overflow at ${w}px on /courses and /courses/1 (note open)`, async ({ page }) => {
    await mockCourses(page);
    await page.setViewportSize({ width: w, height: 800 });
    const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    await page.goto("/courses");
    await expect(page.getByTestId("course-card")).toBeVisible();
    expect(await overflow()).toBeLessThanOrEqual(0);
    await page.goto("/courses/1");
    const row = page.locator('[data-item-id="lec-77"]');
    await row.locator("button[aria-expanded]").click();
    await expect(row.getByTestId("hand-note")).toBeVisible();
    expect(await overflow()).toBeLessThanOrEqual(0);
  });
}
