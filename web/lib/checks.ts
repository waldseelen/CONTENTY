// Receipts and 05-exports reports for the Checks tab.
import fs from "node:fs";
import path from "node:path";
import { readJson, readJsonObject, str, type Parsed } from "./parse";

export type ReceiptRow = { stage: string; verdict: string; recordedAt: string | null; artifactSha: string | null };
export type ReportRow = { name: string; value: Parsed<unknown> };

function jsonNames(dir: string): string[] {
  try {
    return fs.readdirSync(dir).filter((n) => n.endsWith(".json")).sort();
  } catch {
    return [];
  }
}

export function loadReceipts(jobDir: string, flow: string[]): ReceiptRow[] {
  const dir = path.join(jobDir, "receipts");
  const rows: ReceiptRow[] = [];
  for (const n of jsonNames(dir)) {
    const stage = n.slice(0, -5);
    const r = readJsonObject(path.join(dir, n));
    if (r.status !== "ok") {
      rows.push({ stage, verdict: r.status === "invalid" ? "unreadable" : "missing", recordedAt: null, artifactSha: null });
      continue;
    }
    rows.push({ stage, verdict: str(r.data, "verdict") ?? "unknown", recordedAt: str(r.data, "recorded_at"), artifactSha: str(r.data, "artifact_sha256") });
  }
  const order = (s: string): number => {
    const i = flow.indexOf(s);
    return i === -1 ? flow.length : i;
  };
  return rows.sort((a, b) => order(a.stage) - order(b.stage) || a.stage.localeCompare(b.stage));
}

export function loadReports(jobDir: string): ReportRow[] {
  const dir = path.join(jobDir, "05-exports");
  return jsonNames(dir).map((n) => ({ name: n, value: readJson(path.join(dir, n)) }));
}

export function findContactSheet(jobDir: string): string | null {
  const dir = path.join(jobDir, "05-exports");
  try {
    const hit = fs.readdirSync(dir).sort().find((n) => /(contact|qc).*\.(png|jpe?g|webp)$/i.test(n));
    return hit ? `05-exports/${hit}` : null;
  } catch {
    return null;
  }
}

