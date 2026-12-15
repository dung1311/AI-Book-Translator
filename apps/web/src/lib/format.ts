/** Display formatting of numbers, times, statuses and labels in Vietnamese. */

import type { Book, Genre } from "../api/client";

const numberFormat = new Intl.NumberFormat("vi-VN");

export function formatNumber(value: number): string {
  return numberFormat.format(value);
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2).replace(".", ",")} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function genreLabel(genre: Genre): string {
  return genre === "technical" ? "Kỹ thuật" : "Văn học";
}

const LANG_CODES: Record<string, string> = {
  English: "EN",
  French: "FR",
  German: "DE",
  Spanish: "ES",
  Russian: "RU",
  Japanese: "JA",
  Chinese: "ZH",
  Korean: "KO",
  Arabic: "AR",
  Hebrew: "HE",
};

export function langCode(name: string): string {
  return LANG_CODES[name] ?? name.slice(0, 2).toUpperCase();
}

/** Parse a naive UTC timestamp from the API. */
export function parseUtc(value: string): Date {
  return new Date(value.endsWith("Z") ? value : `${value}Z`);
}

export function relativeTime(value: string, now: Date): string {
  const seconds = Math.max(0, (now.getTime() - parseUtc(value).getTime()) / 1000);
  if (seconds < 60) return "Vừa xong";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} phút trước`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  if (days === 1) return "Hôm qua";
  return `${days} ngày trước`;
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return "dưới 1 phút";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} phút`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours} giờ ${rest} phút` : `${hours} giờ`;
}

export function formatDateTime(value: string): string {
  return parseUtc(value).toLocaleString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export type LibraryTab = "all" | "processing" | "review" | "done";

export function isProcessing(book: Book): boolean {
  return book.status === "queued" || book.status === "running" || book.status === "paused";
}

export function needsReview(book: Book): boolean {
  return book.status === "done" && book.review_count + book.failed_count > 0;
}

export function inTab(book: Book, tab: LibraryTab): boolean {
  if (tab === "processing") return isProcessing(book);
  if (tab === "review") return needsReview(book);
  if (tab === "done") return book.status === "done" && !needsReview(book);
  return true;
}

export const STEP_LABELS: Record<string, string> = {
  extract: "Đang trích xuất",
  prepare: "Đang chuẩn bị",
  translate: "Đang dịch",
  render: "Đang dựng PDF",
  retranslate: "Đang dịch lại",
};

/** Return the chapters a form of address applies to, e.g. "từ chương 12". */
export function addressChapters(fromChapter: number): string {
  return fromChapter > 0 ? `từ chương ${fromChapter}` : "cả sách";
}

/** Draft text fields of a form of address being edited. */
export interface AddressDraft {
  speaker: string;
  listener: string;
  self_term: string;
  other_term: string;
  from_chapter: string;
}

export const EMPTY_ADDRESS: AddressDraft = {
  speaker: "",
  listener: "",
  self_term: "",
  other_term: "",
  from_chapter: "",
};

/** Return whether a draft has every required field and a valid first chapter. */
export function addressComplete(draft: AddressDraft): boolean {
  const { from_chapter: chapter, ...required } = draft;
  return (
    Object.values(required).every((value) => value.trim()) &&
    /^\d*$/.test(chapter.trim())
  );
}

/** Convert a form of address into an editable draft. */
export function addressDraft(entry: {
  speaker: string;
  listener: string;
  self_term: string;
  other_term: string;
  from_chapter: number;
}): AddressDraft {
  return {
    speaker: entry.speaker,
    listener: entry.listener,
    self_term: entry.self_term,
    other_term: entry.other_term,
    from_chapter: entry.from_chapter > 0 ? String(entry.from_chapter) : "",
  };
}

/** Convert a draft into the request body of a saved form of address. */
export function addressBody(draft: AddressDraft) {
  return { ...draft, from_chapter: Number(draft.from_chapter.trim() || 0) };
}

export function reviewReason(reason: string): string {
  if (reason === "unchanged") return "bản dịch giống hệt bản gốc";
  if (reason === "lost formatting") return "mất in đậm, in nghiêng hoặc link so với bản gốc";
  const leftover = /^leftover source words: (.+)$/.exec(reason);
  if (leftover) return `còn sót chữ chưa dịch (${leftover[1]})`;
  const letters = /^leftover source letters: (.+)$/.exec(reason);
  if (letters) return `còn sót chữ gốc chưa dịch (${letters[1]})`;
  const stray = /^stray letters: (.+)$/.exec(reason);
  if (stray) return `có chữ nước ngoài không có trong bản gốc (${stray[1]})`;
  const address = /^address: (.+)$/.exec(reason);
  if (address) return `xưng hô chưa đúng (${address[1]})`;
  const ratio = /^length ratio ([\d.]+)$/.exec(reason);
  if (ratio) {
    return Number(ratio[1]) < 1 ? "bản dịch ngắn bất thường" : "bản dịch dài bất thường";
  }
  return reason;
}
