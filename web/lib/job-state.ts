// state.json -> typed JobState, the stage rail derived from it, and the approval / upload flags.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { DEFAULT_TARGET, type Config } from "./config";
import { fileExists, isRecord, readJsonObject, rec, str, strList, bool, type Parsed } from "./parse";

export type StageRecord = { status: "passed" | "failed" | "other"; updatedAt: string | null };

export type JobState = {
  id: string;
  channelId: string;
  format: string;
  topic: string;
  currentStage: string;
  stages: Map<string, StageRecord>;
  targets: string[];
  flow: string[];
  /** true when `targets` / `flow` were absent and the spec defaults were used. */
  legacy: boolean;
};

export type StageCell = {
  name: string;
  label: string;
  what: string;
  status: "passed" | "current" | "pending" | "failed";
  isNext: boolean;
  at: string | null;
};

export type Flags = { approved: boolean; stale: boolean; uploadUnknown: boolean };

export function parseState(id: string, raw: Record<string, unknown>, config: Extract<Config, { ok: true }>): Parsed<JobState> {
  const format = str(raw, "format");
  if (!format) return { status: "invalid", reason: "state.json has no `format`" };
  const source = config.flows.sources.get(format);
  if (!source) return { status: "invalid", reason: `unknown source "${format}"` };
  const hasTargets = "targets" in raw;
  const hasFlow = "flow" in raw;
  const targets = hasTargets ? strList(raw, "targets") : [DEFAULT_TARGET];
  if (!targets || targets.length === 0) return { status: "invalid", reason: "`targets` must be a non-empty list of strings" };
  const flow = hasFlow ? strList(raw, "flow") : source.stages;
  if (!flow || flow.length === 0) return { status: "invalid", reason: "`flow` must be a non-empty list of strings" };
  const stages = new Map<string, StageRecord>();
  const stagesRaw = rec(raw, "stages");
  if (stagesRaw) {
    for (const [name, v] of Object.entries(stagesRaw)) {
      if (!isRecord(v)) continue;
      const s = str(v, "status");
      stages.set(name, { status: s === "passed" || s === "failed" ? s : "other", updatedAt: str(v, "updated_at") });
    }
  }
  return {
    status: "ok",
    data: {
      id,
      channelId: str(raw, "channel_id") ?? "",
      format,
      topic: str(raw, "topic") ?? id,
      currentStage: str(raw, "current_stage") ?? "draft",
      stages,
      targets,
      flow,
      legacy: !hasTargets || !hasFlow,
    },
  };
}

/** Index of the last passed stage in the flow: -1 before the first stage, flow.length - 1 when archived. */
export function progressIndex(state: JobState): number {
  if (state.currentStage === "done") return state.flow.length - 1;
  return state.flow.indexOf(state.currentStage);
}

export function buildRail(state: JobState, config: Extract<Config, { ok: true }>, receiptTimes: Map<string, string>): StageCell[] {
  const cur = progressIndex(state);
  return state.flow.map((name, i) => {
    const info = config.flows.stages.get(name);
    const rec = state.stages.get(name);
    let status: StageCell["status"] = i < cur ? "passed" : i === cur ? "current" : "pending";
    if (rec?.status === "failed" && i > cur) status = "failed";
    const at = rec?.updatedAt ?? receiptTimes.get(name) ?? null;
    return { name, label: info?.label ?? name, what: info?.what ?? "", status, isNext: i === cur + 1, at: status === "pending" ? null : at };
  });
}

export function sha256File(abs: string): string | null {
  try {
    return crypto.createHash("sha256").update(fs.readFileSync(abs)).digest("hex");
  } catch {
    return null;
  }
}

export function readFlags(jobDir: string): Flags {
  const manifest = readJsonObject(path.join(jobDir, "07-publish", "publish-manifest.json"));
  const qc = manifest.status === "ok" ? rec(manifest.data, "qc_summary") : null;
  const approvedSha = qc ? str(qc, "approved_artifacts_sha256") : null;
  const approved = approvedSha !== null || (qc ? bool(qc, "director_approved") === true : false);
  const current = sha256File(path.join(jobDir, "07-publish", "artifacts.json"));
  const stale = approvedSha !== null && current !== null && current !== approvedSha;
  const uploadUnknown = fileExists(path.join(jobDir, "05-exports", "upload_attempt.json")) && !fileExists(path.join(jobDir, "05-exports", "upload.json"));
  return { approved, stale, uploadUnknown };
}

export function readReceiptTimes(jobDir: string): Map<string, string> {
  const out = new Map<string, string>();
  let names: string[] = [];
  try {
    names = fs.readdirSync(path.join(jobDir, "receipts")).filter((n) => n.endsWith(".json"));
  } catch {
    return out;
  }
  for (const n of names) {
    const r = readJsonObject(path.join(jobDir, "receipts", n));
    const at = r.status === "ok" ? str(r.data, "recorded_at") : null;
    if (at) out.set(n.slice(0, -5), at);
  }
  return out;
}
