import { isRecord } from "./parse";

export const decisions = {
  comment: "Comment",
  accept: "Accept edit",
  reject: "Reject edit",
  favorite: "Favorite",
  thumbnail: "Select thumbnail",
};

export type ReviewItem = {
  rel: string;
  revision: string;
  kind: "video" | "audio" | "image" | "text" | "job";
  paragraphs: string[];
};

export type Submission = {
  id: string;
  target: string;
  revision: string;
  decision: keyof typeof decisions;
  note: string;
  atMs: number | null;
  paragraph: number | null;
};

export type Feedback = Submission & { jobId: string; createdAt: string };
export type ReviewData = {
  items: ReviewItem[];
  records: Feedback[];
  warnings: string[];
  blocked: string | null;
  cover: Feedback | null;
  total: number;
};

export function newestFirst(a: Feedback, b: Feedback): number {
  return b.createdAt.localeCompare(a.createdAt) || b.id.localeCompare(a.id);
}

export function decisionKey(entry: Feedback): string | null {
  if (entry.decision === "thumbnail") return "thumbnail";
  if (entry.decision !== "accept" && entry.decision !== "reject") return null;
  return JSON.stringify([entry.target, entry.revision, entry.atMs, entry.paragraph]);
}
export type SaveResult =
  | { status: "saved"; record: Feedback }
  | { status: "error"; code: "INVALID" | "STALE" | "CONFLICT" | "UNAVAILABLE"; message: string };

function isDecision(value: unknown): value is Submission["decision"] {
  return typeof value === "string" && Object.hasOwn(decisions, value);
}

export function parseSubmission(input: unknown): Submission | null {
  if (!isRecord(input)) return null;
  const { id, target, revision, decision, note, atMs, paragraph } = input;
  if (typeof id !== "string" || !/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id)) return null;
  if (typeof target !== "string" || typeof revision !== "string" || !isDecision(decision)) return null;
  if (typeof note !== "string" || note.length > 2000 || (decision === "comment" && !note.trim())) return null;
  if (atMs !== null && (typeof atMs !== "number" || !Number.isSafeInteger(atMs) || atMs < 0)) return null;
  if (paragraph !== null && (typeof paragraph !== "number" || !Number.isSafeInteger(paragraph) || paragraph < 1)) return null;
  if (paragraph !== null && atMs !== null) return null;
  return { id, target, revision, decision, note: note.trim(), atMs, paragraph };
}

export function fitsItem(entry: Submission, item: ReviewItem): boolean {
  if (entry.target !== item.rel || entry.revision !== item.revision) return false;
  if (entry.atMs !== null && item.kind !== "video" && item.kind !== "audio") return false;
  if (entry.paragraph !== null && entry.paragraph > item.paragraphs.length) return false;
  if (entry.decision === "thumbnail" && item.kind !== "image") return false;
  return item.kind !== "job" || entry.decision === "comment";
}
