import type { Page } from "@playwright/test";
import { mockApi } from "./mocks";

export const PNG_1PX = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

const it = (id: string, title: string, url: string) => ({
  id,
  kind: "file",
  title,
  meta: "PDF",
  dismiss_url: `/api/items/${id}/dismiss`,
  restore_url: `/api/items/${id}/restore`,
  description: { fields: [{ label: "Source", value: "Nexus" }], links: [{ label: "Open", url }], quotes: [], tags: [], history: [], actions: [] },
});

export const SUMMARY = {
  document_id: 981,
  title: "AI with Mihirr Sose",
  at: "2026-10-28T04:31:00Z",
  label: "Wed 28 Oct · 10:01 AM",
  duration_min: 88,
  notes_md:
    "## Key ideas\n- **Transformers** replaced recurrence\n- Read *attention* carefully\n\nSee [the paper](https://arxiv.org/abs/1706.03762) and [bad](javascript:alert(1)).\n\n<script>window.pwned = 1</script>\n<img src=x onerror=\"window.pwned=2\">",
  action_items: [
    { title: "Read the attention paper", description: "Section 3 only", assignee: "Shashank Jani", status: "PENDING" },
    { title: "Send the dataset", description: null, assignee: null, status: "DONE" },
  ],
  attendees: [{ name: "Mihirr Sose", email: "m@example.test" }, { name: "Shashank Jani", email: null }],
  url: "https://circleback.ai/meetings/123",
  dismiss_url: "/api/documents/981/dismiss",
};

export const BLOCKS = [
  { type: "text", text: "Week 3 recap", style: "heading", uncertain: false },
  { type: "text", text: "Underlined idea", style: "underlined" },
  { type: "text", text: "Struck idea", style: "struck" },
  { type: "text", text: "Normal line with [?] word", style: "normal", uncertain: true },
  { type: "bullet", level: 0, text: "Top bullet" },
  { type: "bullet", level: 2, text: "Deep bullet" },
  { type: "checkbox", checked: true, level: 0, text: "Done task" },
  { type: "checkbox", checked: false, level: 0, text: "Open task" },
  { type: "box", children: [{ type: "text", text: "Boxed callout", style: "normal" }] },
  { type: "table", rows: [["Metric", "Value"], ["ROE", "18%"]] },
  { type: "tree", root: { text: "Strategy", children: [{ text: "Cost leadership", children: [{ text: "Scale", children: [] }] }, { text: "Differentiation", children: [] }] } },
  { type: "diagram", nodes: [{ id: "n1", text: "Demand", boxed: true }, { id: "n2", text: "Price", boxed: false }], edges: [{ from: "n1", to: "n2", label: "drives" }] },
  { type: "drawing", note: "[drawing: a curve going up]" },
  { type: "hologram", payload: 1 },
];

export const NOTE = {
  id: 1203,
  lecture_id: 77,
  label: "Notes · Wed 28 Oct",
  created_at: "2026-10-28T09:12:00Z",
  image_url: "/api/courses/notes/1203/image",
  blocks: BLOCKS,
  edited: false,
  ai: { model: "gemini-3.5-flash", free_tier: true },
  dismiss_url: "/api/documents/1203/dismiss",
};

const card = (o: Record<string, unknown>) => ({
  instructor_linkedin: "https://www.linkedin.com/in/example",
  kind: "core",
  starts_on: "2026-10-21",
  ends_on: "2026-12-01",
  lectures: 2,
  upcoming: 1,
  materials: 4,
  summaries: 1,
  next_lecture: null,
  ...o,
});

export const COURSE1 = card({ id: 1, name: "AI with Mihirr Sose", instructor: "Mihirr Sose", term: "Term 2", next_lecture: { starts_at: "2026-11-02T04:30:00Z", label: "Mon 2 Nov · 10:00 AM" } });
export const COURSE2 = card({ id: 2, name: "Financial Statement Analysis", instructor: "Riya Mehta", term: "Term 1", kind: "other", lectures: 9, upcoming: 0, materials: 12, summaries: 0 });

export const COURSES = {
  terms: [
    { term: "Term 1", courses: [COURSE2] },
    { term: "Term 2", courses: [COURSE1] },
  ],
  unsorted: { count: 1 },
};

export const LECTURES = [
  {
    id: 77,
    number: 1,
    title: "AI with Mihirr Sose",
    starts_at: "2026-10-28T04:30:00Z",
    ends_at: "2026-10-28T06:00:00Z",
    label: "Wed 28 Oct · 10:00–11:30 AM",
    status: "past",
    room: "Room 4",
    meeting_link: null,
    attendance_required: true,
    notes: "Bring a laptop next time.",
    attachments: [],
    recording: { title: "Session 1", url: "https://youtube.com/watch?v=abc" },
    groups: [
      { key: "resources", title: "Resources", items: [it("r1", "Reading list", "https://example.test/r1")] },
      { key: "post", title: "Post-reads", items: [it("p2", "Post read one", "https://example.test/p2")] },
      { key: "slides", title: "Slides", items: [it("s1", "Deck 1.pptx", "https://example.test/s1")] },
      { key: "pre", title: "Pre-reads", items: [it("p1", "Pre read one", "https://example.test/p1")] },
      { key: "other", title: "Other", items: [] },
    ],
    summary: SUMMARY,
    my_notes: [NOTE],
  },
  {
    id: 78,
    number: 2,
    title: "AI with Mihirr Sose",
    starts_at: "2026-11-02T04:30:00Z",
    ends_at: "2026-11-02T06:00:00Z",
    label: "Mon 2 Nov · 10:00–11:30 AM",
    status: "upcoming",
    room: null,
    meeting_link: null,
    attendance_required: false,
    notes: null,
    attachments: [],
    recording: null,
    groups: [],
    summary: null,
    my_notes: [],
  },
];

export const DETAIL = {
  course: COURSE1,
  lectures: LECTURES,
  course_wide: [{ key: "outline", title: "Course outline", items: [it("o1", "Course outline.pdf", "https://example.test/o1")] }],
};

export const UNSORTED = {
  summaries: [{ ...SUMMARY, document_id: 990, title: "Unmatched call", dismiss_url: "/api/documents/990/dismiss" }],
  picker: [{ course_id: 1, name: "AI with Mihirr Sose", term: "Term 2", lectures: [{ id: 77, label: "Wed 28 Oct · 10:00 AM", number: 1 }, { id: 78, label: "Mon 2 Nov · 10:00 AM", number: 2 }] }],
};

export interface CoursesCalls {
  all: { method: string; path: string; body: unknown }[];
}

/** mockApi + the /api/courses* endpoints. `overrides.notePost` can return [status, json] for the upload POST. */
export async function mockCourses(page: Page, opts: { notePost?: (n: number, body: unknown) => [number, unknown] } = {}) {
  const calls = await mockApi(page);
  const log: CoursesCalls["all"] = [];
  let posts = 0;
  await page.route("**/api/courses**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    let body: unknown = null;
    try {
      body = req.postDataJSON();
    } catch {
      body = null;
    }
    log.push({ method: req.method(), path, body });
    const json = (status: number, data: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(data) });
    if (path.endsWith("/image")) return route.fulfill({ status: 200, contentType: "image/png", body: PNG_1PX });
    if (path === "/api/courses") return json(200, COURSES);
    if (path === "/api/courses/unsorted") return json(200, UNSORTED);
    if (/\/api\/courses\/lectures\/\d+\/notes$/.test(path)) {
      posts += 1;
      const [status, data] = opts.notePost ? opts.notePost(posts, body) : [200, { ...NOTE, id: 2000 + posts, label: "Notes · new" }];
      return json(status, data);
    }
    if (/\/api\/courses\/lectures\/\d+\/summary$/.test(path)) return json(200, LECTURES[0]);
    if (/\/api\/courses\/notes\/\d+$/.test(path) && req.method() === "PATCH") {
      return json(200, { ...NOTE, blocks: (body as { blocks: unknown[] }).blocks, edited: true });
    }
    if (path === "/api/courses/1") return json(200, DETAIL);
    if (/^\/api\/courses\/\d+$/.test(path)) return json(200, { ...DETAIL, course: COURSE2, lectures: [], course_wide: [] });
    return json(404, { detail: "not found" });
  });
  return { calls, log };
}
