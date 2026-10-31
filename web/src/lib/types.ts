/**
 * Mirror of api/schemas.py. Keep field names and shapes identical; the API is the source of truth.
 * The one-line rule: a row surface is icon (from `kind`) + `title` + at most one `meta`.
 */

export type ItemKind =
  | "deadline"
  | "event"
  | "file"
  | "email"
  | "note"
  | "meeting"
  | "answer"
  | "task"
  | "draft"
  | "brief"
  | "tool"
  | "keypoint"
  | "proposal"
  | "source";

export interface DescField {
  label: string;
  value: string;
}

export interface DescQuote {
  text: string;
  doc_title: string;
  location: string;
  link?: string | null;
  laptop_only?: boolean;
}

export interface DescLink {
  label: string;
  url?: string | null;
  laptop_path?: string | null;
}

export interface DescHistory {
  at: string; // ISO datetime (UTC)
  text: string;
}

export interface ItemAction {
  label: string;
  command?: string | null;
  href?: string | null;
  post?: string | null;
}

export interface Description {
  fields: DescField[];
  quotes: DescQuote[];
  links: DescLink[];
  tags: string[];
  history: DescHistory[];
  note?: string | null;
  actions: ItemAction[];
}

export interface ItemOut {
  id: string;
  kind: ItemKind;
  title: string;
  meta?: string | null;
  due_at?: string | null;
  changed?: boolean;
  overdue?: boolean;
  fixture?: boolean;
  description?: Partial<Description>;
  dismiss_url?: string | null;
  restore_url?: string | null;
}

export interface Chip {
  label: string;
  command: string;
}

export interface Section {
  key: string;
  title: string;
  items: ItemOut[];
  tone?: "default" | "warning";
  collapsed?: boolean;
}

export const REFUSAL = "Not found in the documents provided." as const;

export interface MessageResult {
  type: "message";
  text: string;
}
export interface ChipsResult {
  type: "chips";
  text?: string | null;
  chips: Chip[];
}
export interface ItemsResult {
  type: "items";
  items: ItemOut[];
  empty_text?: string | null;
}
export interface AnswerResult {
  type: "answer";
  item: ItemOut;
}
export interface RefusalResult {
  type: "refusal";
  text: typeof REFUSAL;
}
export type TabName = "today" | "courses" | "find" | "revise" | "tools" | "settings";
export interface NavigateResult {
  type: "navigate";
  tab: TabName;
  params: Record<string, string>;
  text?: string | null;
}
export interface PackResult {
  type: "pack";
  pack_key: string;
  header: string;
  sections: Section[];
  timing_ms?: Record<string, number>;
}
export interface DraftResult {
  type: "draft";
  draft_id: string;
  to?: string | null;
  subject: string;
  body: string;
  gmail_compose_url?: string | null;
  note?: string | null;
}
export interface ProposalResult {
  type: "proposal";
  proposal_id: string;
  item: ItemOut;
  confirm_token: string;
}
export interface AddedResult {
  type: "added";
  text: string;
  undo_url?: string | null;
  undo_seconds?: number;
}

export type CommandResult =
  | MessageResult
  | ChipsResult
  | ItemsResult
  | AnswerResult
  | RefusalResult
  | NavigateResult
  | PackResult
  | DraftResult
  | ProposalResult
  | AddedResult;

export interface CommandIn {
  text: string;
  context: Record<string, string>;
}

export interface CommandOut {
  intent: string;
  result: CommandResult;
  debug?: Record<string, unknown> | null;
}

// ---- Endpoint-specific shapes (docs/ARCHITECTURE.md "HTTP API") ----

export interface Me {
  signed_in: boolean;
  email: string | null;
  google_connected: boolean;
  scopes: string[];
  dev_login_available: boolean;
  google_configured?: boolean;
}

export interface TodayOut {
  sections: Section[];
  synced_at?: string | null;
  nexus?: { enabled: boolean; status: string | null };
}

export interface Catalogue {
  terms: { term: string; courses: { id: number | string; name: string; aliases: string[]; count: number }[] }[];
}

export interface SettingsStatus {
  sources: ItemOut[];
  scheduler?: Record<string, unknown>;
  ai?: { provider?: string; policy?: string; models?: Record<string, string> | string[] | string };
  push?: { vapid_public_key?: string | null; devices?: number };
}

export interface DeviceOut {
  id: string | number;
  label: string;
  created_at?: string;
  last_seen_at?: string | null;
  revoked?: boolean;
}

// ---- Courses tab (docs/COURSES_CONTRACT.md) ----

export interface CourseNext {
  starts_at: string; // ISO UTC
  label: string; // IST, ready to display
}

export interface CourseCard {
  id: number;
  name: string;
  instructor: string | null;
  instructor_linkedin: string | null;
  kind: "core" | "other";
  term: string;
  starts_on: string | null; // YYYY-MM-DD
  ends_on: string | null;
  lectures: number;
  upcoming: number;
  materials: number;
  summaries: number;
  next_lecture: CourseNext | null;
}

export interface CoursesResponse {
  terms: { term: string; courses: CourseCard[] }[];
  unsorted: { count: number };
}

export interface ActionItem {
  title: string;
  description?: string | null;
  assignee?: string | null;
  status: "PENDING" | "DONE";
}

export interface Attendee {
  name: string;
  email?: string | null;
}

export interface Summary {
  document_id: number;
  title: string;
  at: string;
  label: string;
  duration_min: number | null;
  notes_md: string;
  action_items: ActionItem[];
  attendees: Attendee[];
  url: string | null;
  dismiss_url: string | null;
}

export interface LinkRef {
  title: string;
  url: string;
}

export interface Lecture {
  id: number;
  number: number | null; // cancelled lectures are listed but not numbered
  title: string;
  starts_at: string;
  ends_at: string;
  label: string;
  status: "upcoming" | "past" | "cancelled";
  room: string | null;
  meeting_link: string | null;
  attendance_required: boolean;
  notes: string | null;
  attachments: LinkRef[];
  recording: LinkRef | null;
  groups: Section[]; // Pre-reads, Slides, Post-reads, Resources, Other (non-empty only)
  summary: Summary | null;
  my_notes: HandNote[]; // newest first
}

export interface CourseDetail {
  course: CourseCard;
  lectures: Lecture[];
  course_wide: Section[];
}

export interface UnsortedResponse {
  summaries: Summary[];
  picker: {
    course_id: number;
    name: string;
    term: string;
    lectures: { id: number; label: string; number: number | null }[];
  }[];
}

export interface TreeNode {
  text: string;
  children: TreeNode[];
}

export interface DiagramNode {
  id: string;
  text: string;
  boxed?: boolean;
}

export interface DiagramEdge {
  from: string;
  to: string;
  label?: string | null;
}

export type TextStyle = "normal" | "heading" | "underlined" | "struck";

export type Block =
  | { type: "text"; text: string; style?: TextStyle; uncertain?: boolean }
  | { type: "bullet"; level: number; text: string; uncertain?: boolean }
  | { type: "checkbox"; checked: boolean; level: number; text: string; uncertain?: boolean }
  | { type: "box"; children: Block[] }
  | { type: "table"; rows: string[][] }
  | { type: "tree"; root: TreeNode }
  | { type: "diagram"; nodes: DiagramNode[]; edges: DiagramEdge[] }
  | { type: "drawing"; note: string };

export interface HandNote {
  id: number;
  lecture_id: number;
  label: string;
  created_at: string;
  image_url: string;
  blocks: Block[];
  edited: boolean;
  ai: { model: string; free_tier: boolean } | null;
  dismiss_url: string | null;
}
