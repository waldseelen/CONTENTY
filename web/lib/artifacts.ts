// 07-publish/artifacts.json (SPEC 9.2): every deliverable, grouped by target. Absent file -> documented fallback.
import fs from "node:fs";
import path from "node:path";
import { isRecord, num, readJsonObject, readText, str } from "./parse";
import { resolveInside } from "./paths";
import { listFilesFlat } from "./filetree";

export type Artifact = {
  id: string;
  role: string;
  target: string;
  kind: "video" | "image" | "text" | "other";
  /** job-relative path, null when it failed the path check */
  path: string | null;
  rawPath: string;
  bytes: number | null;
  width: number | null;
  height: number | null;
  durationS: number | null;
  clip: { clipId: string; start: number | null; end: number | null; title: string | null; caption: string | null; why: string | null } | null;
  text: string | null;
};

export type ArtifactList = { generatedAt: string | null; items: Artifact[] };

export type OutputsView =
  | { source: "artifacts"; list: ArtifactList }
  | { source: "invalid"; reason: string; fallback: FallbackFile[] }
  | { source: "fallback"; fallback: FallbackFile[] };

export type FallbackFile = { rel: string; bytes: number | null };

const TEXT_CAP = 64 * 1024;

function parseArtifact(raw: Record<string, unknown>, jobDir: string): Artifact | null {
  const id = str(raw, "id");
  const rawPath = str(raw, "path");
  if (!id || !rawPath) return null;
  const kindRaw = str(raw, "kind");
  const kind = kindRaw === "video" || kindRaw === "image" || kindRaw === "text" ? kindRaw : "other";
  const safe = resolveInside(jobDir, rawPath);
  const clipId = str(raw, "clip_id");
  let text: string | null = null;
  if (safe.ok && kind === "text") {
    const t = readText(safe.abs);
    text = t.status === "ok" ? t.data.slice(0, TEXT_CAP) : null;
  }
  return {
    id,
    role: str(raw, "role") ?? "",
    target: str(raw, "target") ?? "",
    kind,
    path: safe.ok ? safe.rel : null,
    rawPath,
    bytes: num(raw, "bytes"),
    width: num(raw, "width"),
    height: num(raw, "height"),
    durationS: num(raw, "duration_s"),
    clip: clipId ? { clipId, start: num(raw, "start"), end: num(raw, "end"), title: str(raw, "title"), caption: str(raw, "caption"), why: str(raw, "why") } : null,
    text,
  };
}

export function fallbackFiles(jobDir: string): FallbackFile[] {
  const out = listFilesFlat(path.join(jobDir, "07-publish"), "07-publish");
  const final = path.join(jobDir, "05-exports", "final.mp4");
  try {
    out.unshift({ rel: "05-exports/final.mp4", bytes: fs.statSync(final).size });
  } catch {
    // no master render yet
  }
  return out;
}

export function loadOutputs(jobDir: string): OutputsView {
  const raw = readJsonObject(path.join(jobDir, "07-publish", "artifacts.json"));
  if (raw.status === "missing") return { source: "fallback", fallback: fallbackFiles(jobDir) };
  if (raw.status === "invalid") return { source: "invalid", reason: raw.reason, fallback: fallbackFiles(jobDir) };
  const list = raw.data["artifacts"];
  if (!Array.isArray(list)) return { source: "invalid", reason: "`artifacts` is not a list", fallback: fallbackFiles(jobDir) };
  const items: Artifact[] = [];
  for (const entry of list) {
    if (!isRecord(entry)) continue;
    const a = parseArtifact(entry, jobDir);
    if (a) items.push(a);
  }
  return { source: "artifacts", list: { generatedAt: str(raw.data, "generated_at"), items } };
}

export function groupByTarget(items: Artifact[]): Map<string, Artifact[]> {
  const out = new Map<string, Artifact[]>();
  for (const a of items) out.set(a.target, [...(out.get(a.target) ?? []), a]);
  return out;
}


export function pickMaster(view: OutputsView, jobDir: string): { videoPath: string | null; thumbPath: string | null; durationS: number | null; bytes: number | null } {
  const has = (rel: string): boolean => fs.existsSync(path.join(jobDir, rel));
  let videoPath: string | null = null;
  let thumbPath: string | null = null;
  let durationS: number | null = null;
  let bytes: number | null = null;
  if (view.source === "artifacts") {
    const masters = view.list.items.filter((a) => a.role === "master" && a.path !== null);
    const v = masters.find((a) => a.kind === "video");
    const t = masters.find((a) => a.kind === "image");
    videoPath = v?.path ?? null;
    thumbPath = t?.path ?? null;
    durationS = v?.durationS ?? null;
    bytes = v?.bytes ?? null;
  }
  if (!videoPath && has("05-exports/final.mp4")) videoPath = "05-exports/final.mp4";
  if (!thumbPath && has("07-publish/youtube/thumbnail.png")) thumbPath = "07-publish/youtube/thumbnail.png";
  return { videoPath, thumbPath, durationS, bytes };
}
