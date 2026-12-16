/** Typed client of the application REST API. */

export type ProfileKey = "local" | "cloud";
export type Genre = "technical" | "literary";
export type JobStatus = "queued" | "running" | "paused" | "cancelled" | "done" | "failed";
export type JobStep = "extract" | "prepare" | "translate" | "render" | "retranslate";

export interface Book {
  id: string;
  title: string;
  author: string;
  file_name: string;
  page_count: number;
  genre: Genre;
  source_lang: string;
  profile: ProfileKey;
  profile_label: string;
  model: string;
  status: JobStatus;
  step: JobStep | null;
  progress_done: number;
  progress_total: number;
  eta_s: number | null;
  message: string;
  translated_count: number;
  failed_count: number;
  review_count: number;
  has_translation: boolean;
  has_output: boolean;
  web_research: boolean;
  review_glossary: boolean;
  prepared: boolean;
  created_at: string;
  updated_at: string;
}

export interface Upload {
  upload_id: string;
  file_name: string;
  size_bytes: number;
  page_count: number;
  has_text_layer: boolean;
  title: string;
  author: string;
  detected_lang: string | null;
}

export interface ModelChoice {
  profile: ProfileKey;
  label: string;
  model: string;
}

export interface Options {
  languages: { name: string; label: string }[];
  default_language: string;
  models: ModelChoice[];
  default_profile: ProfileKey;
}

export interface Mark {
  kind: "italic" | "bold" | "code" | "link" | "footnote_ref" | "math";
  label: string | null;
  href: string | null;
}

export interface SourceCell {
  text: string;
  header: boolean;
  row_span: number;
  col_span: number;
}

export interface Box {
  page: number;
  bbox: [number, number, number, number];
}

export interface Block {
  id: string;
  type: string;
  boxes: Box[];
  source: string;
  source_cells: SourceCell[][] | null;
  marks: Record<string, Mark>;
  footnote_label: string | null;
  status: "translated" | "failed" | "skipped";
  translation: string | null;
  cells: string[][] | null;
  review: string[];
  error: string | null;
  manual: boolean;
  /** True for a figure placed on the same row as the block before it in the source. */
  row_with_previous: boolean;
  /** HTML of each LaTeX math segment (source without `$`) found in the table cells. */
  math: Record<string, string>;
}

export interface BookDocument {
  book: Book;
  page_count: number;
  blocks: Block[];
}

export interface BlockTranslation {
  status: Block["status"];
  translation: string | null;
  cells: string[][] | null;
  review: string[];
  error: string | null;
  manual: boolean;
  math: Record<string, string>;
}

export interface Revision {
  id: number;
  kind: "manual" | "retranslate";
  previous_text: string | null;
  text: string | null;
  note: string;
  created_at: string;
}

export interface Term {
  id: number;
  source: string;
  target: string;
  kind: "person" | "place" | "organization" | "term";
  origin: "manual" | "auto";
  block_count: number;
}

export interface Address {
  id: number;
  speaker: string;
  listener: string;
  self_term: string;
  other_term: string;
  /** First chapter the entry applies to; 0 for the whole book. */
  from_chapter: number;
  origin: "manual" | "auto";
}

export interface Notes {
  book: Book;
  prepared: boolean;
  summary: string;
  style: string;
  characters: { name: string; gender: string; role: string; age: string }[];
  sources: { title: string; url: string }[];
  research_message: string;
  terms: Term[];
  address: Address[];
}

export interface Affected {
  block_id: string;
  page: number;
  source: string;
  translation: string | null;
  manual: boolean;
}

export interface Proposal {
  id: number;
  block_id: string;
  page: number;
  source: string;
  before: string | null;
  after: string;
  note: string;
  /** Whether the translation changed since the proposal was made. */
  stale: boolean;
}

export interface Preview {
  total: number;
  manual: number;
  blocks: Affected[];
}

export interface Qa {
  missing_glyphs: string[];
  blank_pages: number[];
  overflow_pages: number[];
  stranded_heading_pages: number[];
  expected_blocks: number;
  rendered_blocks: number;
  failed_blocks: number;
  review_blocks: number;
  page_count: number;
}

export interface Choice {
  key: string;
  label: string;
}

export interface ExportInfo {
  profiles: Choice[];
  paper_sizes: Choice[];
  body_fonts: string[];
  default_profile: string;
  default_paper: string;
  profile_metrics: Record<string, { font_size_pt: number; margin: string }>;
  review_count: number;
  failed_count: number;
  qa: Qa | null;
  has_output: boolean;
}

export interface ExportRequest {
  profile: string;
  paper: string;
  body_font: string;
  font_size_pt: number | null;
  margin: string | null;
}

export interface Endpoint {
  base_url: string;
  model: string;
}

export interface RuntimeEndpoint extends Endpoint {
  concurrency: number;
}

export interface CloudEndpoint extends RuntimeEndpoint {
  requests_per_minute: number;
  tokens_per_minute: number;
}

export type CloudLimit = "concurrency" | "requests_per_minute" | "tokens_per_minute";

export interface Settings {
  default_profile: ProfileKey;
  local: { runtime: "ollama" | "vllm"; runtimes: Record<"ollama" | "vllm", RuntimeEndpoint> };
  cloud: CloudEndpoint;
  has_api_key: boolean;
  api_key_hint: string | null;
}

export interface SystemLink {
  key: string;
  label: string;
  description: string;
  url: string;
  up: boolean;
}

export interface SystemLinks {
  links: SystemLink[];
}

export interface StorageGroup {
  key: string;
  title: string | null;
  prefix: string | null;
  objects: number;
  bytes: number;
}

export interface Storage {
  objects: number;
  bytes: number;
  groups: StorageGroup[];
}

export interface StorageFile {
  key: string;
  bytes: number;
  modified: string;
}

export interface ProbeLevel {
  concurrency: number;
  requests: number;
  errors: number;
  seconds: number;
  tokens_per_s: number;
  latency_p50_s: number;
  error: string;
}

export interface ProbeResult {
  levels: ProbeLevel[];
  suggested: number | null;
}

export interface ConnectionResult {
  ok: boolean;
  models: string[];
  error: string | null;
}

/** Error carrying the HTTP status and the server's message. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail) message = JSON.stringify(body.detail);
    } catch {
      // Response body is not JSON; keep the status text.
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export interface UsageRow {
  day: string;
  profile: string;
  model: string;
  requests: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
}

export interface Usage {
  days: number;
  rows: UsageRow[];
  outbox: { pending: number; oldest_age_s: number | null };
}

export interface Notice {
  event_id: string;
  book_id: string;
  level: "success" | "warning" | "error";
  text: string;
  occurred_at: string;
}

export const api = {
  options: () => request<Options>("/api/options"),
  books: () => request<Book[]>("/api/books"),
  book: (id: string) => request<Book>(`/api/books/${id}`),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Upload>("/api/uploads", { method: "POST", body: form });
  },
  createBook: (body: {
    upload_id: string;
    title: string;
    author: string;
    genre: Genre;
    source_lang: string;
    profile: ProfileKey;
    model: string;
    web_research: boolean;
    review_glossary: boolean;
  }) => request<Book>("/api/books", json("POST", body)),
  changeModel: (id: string, profile: ProfileKey, model: string) =>
    request<Book>(`/api/books/${id}`, json("PATCH", { profile, model })),
  deleteBook: (id: string) => request<void>(`/api/books/${id}`, { method: "DELETE" }),
  pause: (id: string) => request<Book>(`/api/books/${id}/pause`, { method: "POST" }),
  cancel: (id: string) => request<Book>(`/api/books/${id}/cancel`, { method: "POST" }),
  resume: (id: string) => request<Book>(`/api/books/${id}/resume`, { method: "POST" }),
  extractAgain: (id: string) => request<Book>(`/api/books/${id}/extract-again`, { method: "POST" }),
  document: (id: string) => request<BookDocument>(`/api/books/${id}/document`),
  editBlock: (id: string, blockId: string, text: string) =>
    request<BlockTranslation>(`/api/books/${id}/blocks/${blockId}`, json("PUT", { text })),
  retranslateBlock: (id: string, blockId: string) =>
    request<BlockTranslation>(`/api/books/${id}/blocks/${blockId}/retranslate`, {
      method: "POST",
    }),
  history: (id: string, blockId: string) =>
    request<Revision[]>(`/api/books/${id}/blocks/${blockId}/history`),
  glossary: (id: string) => request<Term[]>(`/api/books/${id}/glossary`),
  previewTerm: (id: string, source: string, target: string) =>
    request<Preview>(`/api/books/${id}/glossary/preview`, json("POST", { source, target })),
  saveTerm: (id: string, source: string, target: string, retranslate: boolean) =>
    request<Term>(`/api/books/${id}/glossary`, json("POST", { source, target, retranslate })),
  deleteTerm: (id: string, termId: number) =>
    request<void>(`/api/books/${id}/glossary/${termId}`, { method: "DELETE" }),
  notes: (id: string) => request<Notes>(`/api/books/${id}/notes`),
  saveNotes: (id: string, summary: string, style: string) =>
    request<Notes>(`/api/books/${id}/notes`, json("PUT", { summary, style })),
  saveAddress: (id: string, entry: Omit<Address, "id" | "origin">) =>
    request<Address>(`/api/books/${id}/address`, json("POST", entry)),
  systemLinks: () => request<SystemLinks>("/api/system/links"),
  storage: () => request<Storage>("/api/system/storage"),
  storageFiles: (prefix: string) =>
    request<StorageFile[]>(`/api/system/storage/files?prefix=${encodeURIComponent(prefix)}`),
  storageObjectUrl: (key: string) => `/api/system/storage/object?key=${encodeURIComponent(key)}`,
  retranslateFailed: (id: string) =>
    request<number>(`/api/books/${id}/retranslate-failed`, { method: "POST" }),
  proposals: (id: string) => request<Proposal[]>(`/api/books/${id}/proposals`),
  acceptProposals: (id: string, ids: number[]) =>
    request<{ applied: number; stale: number }>(`/api/books/${id}/proposals/accept`, json("POST", { ids })),
  rejectProposals: (id: string, ids: number[]) =>
    request<void>(`/api/books/${id}/proposals/reject`, json("POST", { ids })),
  deleteAddress: (id: string, addressId: number) =>
    request<void>(`/api/books/${id}/address/${addressId}`, { method: "DELETE" }),
  prepareAgain: (id: string) => request<Book>(`/api/books/${id}/prepare`, { method: "POST" }),
  exportInfo: (id: string) => request<ExportInfo>(`/api/books/${id}/export`),
  exportPdf: (id: string, body: ExportRequest) =>
    request<Qa>(`/api/books/${id}/export`, json("POST", body)),
  settings: () => request<Settings>("/api/settings"),
  saveSettings: (body: Omit<Settings, "has_api_key" | "api_key_hint"> & { api_key: string | null }) =>
    request<Settings>("/api/settings", json("PUT", body)),
  deleteApiKey: () => request<Settings>("/api/settings/api-key", { method: "DELETE" }),
  usage: (days: number) => request<Usage>(`/api/usage?days=${days}`),
  probeConcurrency: (profile: ProfileKey, base_url: string, model: string, api_key: string | null) =>
    request<ProbeResult>("/api/settings/probe", json("POST", { profile, base_url, model, api_key })),
  testConnection: (profile: ProfileKey, base_url: string, api_key: string | null) =>
    request<ConnectionResult>("/api/settings/test", json("POST", { profile, base_url, api_key })),
};

export const urls = {
  thumbnail: (id: string) => `/api/books/${id}/thumbnail.png`,
  sourcePdf: (id: string) => `/api/books/${id}/source.pdf`,
  output: (id: string, name: string, download = false) =>
    `/api/books/${id}/output/${name}${download ? "?download=true" : ""}`,
  blockImage: (id: string, blockId: string) => `/api/books/${id}/blocks/${blockId}/image.png`,
  markImage: (id: string, blockId: string, mark: string) =>
    `/api/books/${id}/blocks/${blockId}/marks/${mark}.png`,
  events: "/api/events",
  notifications: "/api/notifications",
};
