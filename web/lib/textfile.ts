// Reads one text file of a job for the Files tab. Size-capped; the path goes through resolveInside.
import fs from "node:fs";
import path from "node:path";
import { resolveInside } from "./paths";

const TEXT = new Set([".md", ".txt", ".json", ".srt", ".vtt", ".ass", ".csv"]);
const MAX_BYTES = 512 * 1024;

export type TextKind = "markdown" | "json" | "plain";
export type TextFile =
  | { status: "ok"; rel: string; kind: TextKind; text: string }
  | { status: "missing"; rel: string }
  | { status: "refused"; rel: string; reason: string };

export function isTextName(name: string): boolean {
  return TEXT.has(path.extname(name).toLowerCase());
}

export function loadTextFile(jobDir: string, rel: string): TextFile {
  const safe = resolveInside(jobDir, rel);
  if (!safe.ok) return { status: "refused", rel, reason: safe.code };
  if (!isTextName(safe.rel)) return { status: "refused", rel: safe.rel, reason: "Not a text file the viewer opens." };
  try {
    const size = fs.statSync(safe.abs).size;
    if (size > MAX_BYTES) return { status: "refused", rel: safe.rel, reason: `File is larger than ${MAX_BYTES / 1024} KB.` };
    const ext = path.extname(safe.rel).toLowerCase();
    const kind: TextKind = ext === ".md" ? "markdown" : ext === ".json" ? "json" : "plain";
    return { status: "ok", rel: safe.rel, kind, text: fs.readFileSync(safe.abs, "utf8").replace(/^﻿/, "") };
  } catch {
    return { status: "missing", rel: safe.rel };
  }
}

/** Markdown notes the creator reads before working: every .md directly in 00-source/. */
export function listNotes(jobDir: string): string[] {
  try {
    return fs.readdirSync(path.join(jobDir, "00-source"), { withFileTypes: true })
      .filter((e) => e.isFile() && e.name.toLowerCase().endsWith(".md"))
      .map((e) => `00-source/${e.name}`)
      .sort();
  } catch {
    return [];
  }
}
