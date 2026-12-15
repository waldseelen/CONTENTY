import fs from "node:fs";
import path from "node:path";
import { createHash, randomUUID } from "node:crypto";
import { loadConfig } from "./config";
import { mediaKind } from "./filetree";
import { parseState } from "./job-state";
import { isErrno, readJsonObject } from "./parse";
import { resolveInside, studioRoot } from "./paths";
import { isJobId } from "./studio";
import { fitsItem, newestFirst, parseSubmission, type Feedback, type ReviewData, type ReviewItem, type SaveResult, type Submission } from "./review";

const sources = ["05-exports", "02-cut", "03-graphics", "00-source", "06-metadata", "04-audio", "07-publish", "01-raw"];
const MAX_RECORDS = 4096;
const historyFull = "Review history is full. Existing feedback is available. No new entries can be saved.";
const unavailable: SaveResult = { status: "error", code: "UNAVAILABLE", message: "Review storage unavailable. Check the job folder and retry." };

function isRealDir(dir: string): boolean {
  return fs.lstatSync(dir, { throwIfNoEntry: false })?.isDirectory() === true;
}

// Only descend through actual directories. A junction can otherwise redirect a job-local write.
function jobRoot(id: string): string | null {
  if (!isJobId(id) || id.endsWith(".")) return null;
  const jobs = path.join(fs.realpathSync(studioRoot()), "jobs");
  const dir = resolveInside(jobs, id);
  if (!dir.ok || !isRealDir(jobs) || !isRealDir(dir.abs)) return null;
  const state = path.join(dir.abs, "state.json");
  if (!fs.lstatSync(state, { throwIfNoEntry: false })?.isFile()) return null;
  const raw = readJsonObject(state);
  const config = loadConfig();
  if (!config.ok || raw.status !== "ok" || ("job_id" in raw.data && raw.data["job_id"] !== id)) return null;
  const parsed = parseState(id, raw.data, config);
  return parsed.status === "ok" ? dir.abs : null;
}

type Storage = { status: "ready"; folder: string } | { status: "missing" } | { status: "blocked"; message: string };

function reviewDir(dir: string, create: boolean): Storage {
  const metadata = path.join(dir, "06-metadata");
  const folder = path.join(metadata, "review");
  try {
    for (const current of [metadata, folder]) {
      if (!fs.lstatSync(current, { throwIfNoEntry: false })) {
        if (!create) return { status: "missing" };
        try {
          fs.mkdirSync(current);
        } catch (cause) {
          if (!isErrno(cause, "EEXIST")) throw cause;
        }
      }
      if (!isRealDir(current)) return { status: "blocked", message: "Unsafe review directory. Use a regular job folder." };
    }
    fs.accessSync(folder, fs.constants.R_OK | fs.constants.W_OK);
    return { status: "ready", folder };
  } catch (cause) {
    console.error("REVIEW_DIRECTORY_UNAVAILABLE", cause);
    return { status: "blocked", message: "Review directory is inaccessible. Check its permissions." };
  }
}

function inventory(dir: string, warnings: string[]): ReviewItem[] {
  const items: ReviewItem[] = [{ rel: "", revision: "job", kind: "job", paragraphs: [] }];
  let bytesLeft = 512 * 1024;
  let remaining = 800;
  function visit(folder: string, depth: number): void {
    const safe = resolveInside(dir, folder);
    if (!safe.ok || !isRealDir(safe.abs)) return;
    const entries = fs.readdirSync(safe.abs, { withFileTypes: true });
    for (const entry of entries.sort((a,b) => a.name.localeCompare(b.name))) {
      if (--remaining < 0) return;
      const rel = folder + "/" + entry.name;
      if (entry.name.startsWith(".") || rel === "06-metadata/review") continue;
      if (entry.isDirectory() && depth < 2) visit(rel, depth + 1);
      if (!entry.isFile()) continue;
      const kind = mediaKind(rel) ?? (/\.(md|txt|srt|vtt)$/i.test(rel) || entry.name === "narration.json" ? "text" : null);
      const file = resolveInside(dir, rel);
      if (!kind || !file.ok) continue;
      const stat = fs.lstatSync(file.abs, { bigint: true, throwIfNoEntry: false });
      if (!stat?.isFile()) continue;
      const revision = createHash("sha256").update([rel, stat.ino, stat.size, stat.mtimeNs, stat.ctimeNs].join("|")).digest("hex");
      let paragraphs: string[] = [];
      if (kind === "text") {
        if (stat.size > bytesLeft) {
          warnings.push("Text preview limit reached. Open larger documents in Files.");
          continue;
        }
        bytesLeft -= Number(stat.size);
        const text = fs.readFileSync(file.abs, "utf8").trim();
        if (!text) continue;
        paragraphs = text.split(/\r?\n\s*\r?\n/);
      }
      items.push({ rel, revision, kind, paragraphs });
    }
  }
  for (const folder of sources) {
    if (remaining < 0) break;
    visit(folder, 0);
  }
  if (remaining < 0) warnings.push("Large job. Some files are only available in Files.");
  return items;
}

function readRecord(file: string, jobId: string): Feedback | null {
  const stat = fs.lstatSync(file, { throwIfNoEntry: false });
  if (!stat?.isFile() || stat.size > 32 * 1024) return null;
  const parsed = readJsonObject(file);
  if (parsed.status !== "ok") return null;
  const entry = parseSubmission(parsed.data);
  const { createdAt } = parsed.data;
  if (!entry || path.basename(file) !== entry.id + ".json" || parsed.data.jobId !== jobId ||
      typeof createdAt !== "string" || !Number.isFinite(Date.parse(createdAt))) return null;
  return { ...entry, jobId, createdAt };
}

// Stop counting as soon as the job's bounded review history is full.
function atCapacity(folder: string): boolean {
  const files = fs.opendirSync(folder);
  let count = 0;
  try {
    for (let file = files.readSync(); file; file = files.readSync()) {
      if (file.name.endsWith(".json") && ++count >= MAX_RECORDS) return true;
    }
    return false;
  } finally {
    files.closeSync();
  }
}

// Review files are immutable. Reduce decisions before limiting the visible history.
export function loadReview(jobId: string, history?: string): ReviewData | null {
  try {
    const dir = jobRoot(jobId);
    if (!dir) return null;
    const warnings: string[] = [];
    const storage = reviewDir(dir, false);
    const items = inventory(dir, warnings);
    let blocked = storage.status === "blocked" ? storage.message : null;
    const records: Feedback[] = [];
    if (storage.status === "ready") {
      const files = fs.opendirSync(storage.folder);
      try {
        let count = 0;
        for (let file = files.readSync(); file; file = files.readSync()) {
          if (!file.name.endsWith(".json")) continue;
          if (++count > MAX_RECORDS) {
            blocked = "Review is over capacity. History is incomplete. Check the job folder before using these decisions.";
            break;
          }
          if (count === MAX_RECORDS) blocked = historyFull;
          const safe = resolveInside(storage.folder, file.name);
          const record = safe.ok && file.isFile() ? readRecord(safe.abs, jobId) : null;
          if (record) records.push(record);
          else warnings.push("An unreadable feedback record was skipped.");
        }
      } finally {
        files.closeSync();
      }
    }
    const limit = history && /^\d{1,4}$/.test(history) ? Math.max(100, Number(history)) : 100;
    records.sort(newestFirst);
    return {
      items, records: records.slice(0, limit), total: records.length,
      cover: records.find((entry) => entry.decision === "thumbnail") ?? null,
      blocked,
      warnings: [...new Set(warnings)],
    };
  } catch (cause) {
    console.error("REVIEW_READ_FAILED", cause);
    return null;
  }
}

function replay(file: string, jobId: string, input: Submission): SaveResult {
  const previous = readRecord(file, jobId);
  if (previous && JSON.stringify(parseSubmission(previous)) === JSON.stringify(input)) {
    return { status: "saved", record: previous };
  }
  return { status: "error", code: "CONFLICT", message: "This submission ID was already used. Check the history." };
}

// Publish a fully written file without replacing a concurrent submission with the same ID.
export function saveReview(jobId: string, value: unknown): SaveResult {
  const invalid: SaveResult = { status: "error", code: "INVALID", message: "Check your feedback and the selected item." };
  const input = parseSubmission(value);
  if (!input) return invalid;
  try {
    const dir = jobRoot(jobId);
    if (!dir) return unavailable;
    const existing = reviewDir(dir, false);
    if (existing.status === "blocked") return unavailable;
    const name = input.id + ".json";
    if (existing.status === "ready") {
      const prior = path.join(existing.folder, name);
      if (fs.lstatSync(prior, { throwIfNoEntry: false })) return replay(prior, jobId, input);
      if (atCapacity(existing.folder)) return { status: "error", code: "UNAVAILABLE", message: historyFull };
    }
    const item = inventory(dir, []).find((candidate) => candidate.rel === input.target);
    if (!item || item.revision !== input.revision) {
      return { status: "error", code: "STALE", message: "This item changed. Check the new version before leaving feedback." };
    }
    if (!fitsItem(input, item)) return invalid;
    const storage = reviewDir(dir, true);
    if (storage.status !== "ready") return unavailable;
    const { folder } = storage;
    const file = path.join(folder, name);
    const record = { ...input, jobId, createdAt: new Date().toISOString() };
    const tmp = path.join(folder, "." + randomUUID() + ".tmp");
    fs.writeFileSync(tmp, JSON.stringify(record, null, 2) + "\n", { flag: "wx", mode: 0o600 });
    try {
      fs.linkSync(tmp, file);
    } catch (cause) {
      if (!isErrno(cause, "EEXIST")) throw cause;
      return replay(file, jobId, input);
    } finally {
      try {
        fs.unlinkSync(tmp);
      } catch (cleanup) {
        // A published record is durable even if the filesystem delays removing its temporary name.
        console.warn("REVIEW_TEMP_CLEANUP_FAILED", cleanup);
      }
    }
    return { status: "saved", record };
  } catch (cause) {
    console.error("REVIEW_WRITE_FAILED", cause);
    return unavailable;
  }
}
