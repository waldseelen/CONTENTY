// Studio listing: profile, channels, jobs. Read-only; every path goes through resolveInside.
import fs from "node:fs";
import path from "node:path";
import type { Config } from "./config";
import { buildRail, parseState, progressIndex, readFlags, readReceiptTimes, type Flags, type JobState, type StageCell } from "./job-state";
import { num, readJsonObject, readText, rec, str, type Parsed } from "./parse";
import { resolveInside, studioRoot } from "./paths";

const JOB_ID = /^[\p{L}\p{N}][\p{L}\p{N}._-]*$/u;
const CHANNEL_ID = /^[a-z0-9][a-z0-9_-]{1,63}$/;

export function isJobId(id: string): boolean {
  return JOB_ID.test(id);
}

export type Channel = {
  id: string;
  displayName: string;
  lang: string;
  video: string;
  canFaceless: boolean;
  videoWidth: number | null;
  videoHeight: number | null;
};

export type JobRow =
  | { status: "ok"; state: JobState; rail: StageCell[]; flags: Flags; updatedAt: string | null }
  | { status: "invalid"; id: string; reason: string };

export type Profile = { present: boolean; name: string | null; markdown: string };

export function jobsDir(): string {
  return path.join(studioRoot(), "jobs");
}

export function loadProfile(): Profile {
  const text = readText(path.join(studioRoot(), "PROFILE.md"));
  if (text.status !== "ok") return { present: false, name: null, markdown: "" };
  const m = /^\s*[-*]\s*\*\*Name:\*\*\s*(.+)$/im.exec(text.data);
  const name = m?.[1]?.trim() ?? "";
  const placeholder = name === "" || /^\{\{.*\}\}$/.test(name);
  return { present: true, name: placeholder ? null : name, markdown: text.data };
}

function parseChannel(id: string, raw: Record<string, unknown>): Channel {
  const video = rec(raw, "video");
  const w = video ? num(video, "width") : null;
  const h = video ? num(video, "height") : null;
  return {
    id,
    displayName: str(raw, "display_name") ?? id,
    lang: str(raw, "lang") ?? "",
    video: w !== null && h !== null ? `${w}x${h}` : "",
    canFaceless: rec(raw, "tts") !== null,
    videoWidth: w,
    videoHeight: h,
  };
}

function dirNames(abs: string): string[] {
  try {
    return fs.readdirSync(abs, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
  } catch {
    return [];
  }
}

export function loadChannels(): Channel[] {
  const root = studioRoot();
  const out: Channel[] = [];
  for (const name of dirNames(root).sort()) {
    if (name === "jobs" || !CHANNEL_ID.test(name)) continue;
    const lock = readJsonObject(path.join(root, name, "channel.json"));
    if (lock.status === "ok") out.push(parseChannel(name, lock.data));
  }
  return out;
}

export function loadChannelDetail(id: string): Parsed<{ channel: Channel; lock: Record<string, unknown>; channelMd: Parsed<string>; strategyMd: Parsed<string> }> {
  if (!CHANNEL_ID.test(id) || id === "jobs") return { status: "missing" };
  const dir = resolveInside(studioRoot(), id);
  if (!dir.ok) return { status: "missing" };
  const lock = readJsonObject(path.join(dir.abs, "channel.json"));
  if (lock.status !== "ok") return lock;
  return {
    status: "ok",
    data: {
      channel: parseChannel(id, lock.data),
      lock: lock.data,
      channelMd: readText(path.join(dir.abs, "CHANNEL.md")),
      strategyMd: readText(path.join(dir.abs, "STRATEGY.md")),
    },
  };
}

function mtimeIso(abs: string): string | null {
  try {
    return fs.statSync(abs).mtime.toISOString();
  } catch {
    return null;
  }
}

export function loadJobRow(id: string, config: Extract<Config, { ok: true }>): JobRow {
  const dirRes = resolveInside(jobsDir(), id);
  if (!dirRes.ok || !isJobId(id)) return { status: "invalid", id, reason: "bad job id" };
  const statePath = path.join(dirRes.abs, "state.json");
  const raw = readJsonObject(statePath);
  if (raw.status !== "ok") return { status: "invalid", id, reason: raw.status === "invalid" ? raw.reason : "state.json missing" };
  const state = parseState(id, raw.data, config);
  if (state.status !== "ok") return { status: "invalid", id, reason: state.status === "invalid" ? state.reason : "unreadable state" };
  const times = readReceiptTimes(dirRes.abs);
  const rail = buildRail(state.data, config, times);
  const stamps = [...rail.map((c) => c.at), mtimeIso(statePath)].filter((s): s is string => s !== null);
  const updatedAt = stamps.length ? stamps.reduce((a, b) => (Date.parse(a) >= Date.parse(b) ? a : b)) : null;
  return { status: "ok", state: state.data, rail, flags: readFlags(dirRes.abs), updatedAt };
}

export function loadJobRows(config: Extract<Config, { ok: true }>): JobRow[] {
  const rows = dirNames(jobsDir()).filter(isJobId).map((id) => loadJobRow(id, config));
  const stamp = (r: JobRow): number => (r.status === "ok" && r.updatedAt ? Date.parse(r.updatedAt) : 0);
  return rows.sort((a, b) => stamp(b) - stamp(a));
}

export function isDone(state: JobState): boolean {
  return state.currentStage === "done";
}

export function progress(state: JobState): { n: number; total: number } {
  return { n: progressIndex(state) + 1, total: state.flow.length };
}


