// One job, resolved: folder on disk + typed state + rail + flags.
import type { Config } from "./config";
import type { Flags, JobState, StageCell } from "./job-state";
import { resolveInside } from "./paths";
import { isJobId, jobsDir, loadJobRow } from "./studio";
import type { Parsed } from "./parse";

export type JobView = { id: string; dir: string; state: JobState; rail: StageCell[]; flags: Flags; updatedAt: string | null };

export function loadJob(id: string, config: Extract<Config, { ok: true }>): Parsed<JobView> {
  if (!isJobId(id)) return { status: "missing" };
  const dir = resolveInside(jobsDir(), id);
  if (!dir.ok) return { status: "missing" };
  const row = loadJobRow(id, config);
  if (row.status === "invalid") return row.reason === "state.json missing" ? { status: "missing" } : { status: "invalid", reason: row.reason };
  return { status: "ok", data: { id, dir: dir.abs, state: row.state, rail: row.rail, flags: row.flags, updatedAt: row.updatedAt } };
}
