// 00-source/strategy.json, the scores in 05-exports/strategy_ok.json (receipt metrics as fallback), 00-source/outline.md.
import path from "node:path";
import { isRecord, num, readJsonObject, readText, rec, str, strList, type Parsed } from "./parse";

export type StrategyCard = {
  viewer: string | null;
  problem: string | null;
  whyNow: string | null;
  promise: string | null;
  hook: string | null;
  title: string | null;
  titleCandidates: string[];
  thumbnailText: string | null;
  thumbnailConcept: string | null;
  descriptionOpening: string | null;
  payoff: string | null;
};

export type StrategyScores = { titleScore: number | null; hookVerdict: number | null; hookBand: string | null; hookWeakest: string | null; passed: boolean | null };

export type StrategyView = { card: Parsed<StrategyCard>; scores: StrategyScores | null; outline: Parsed<string> };

function pickScores(source: Record<string, unknown>): StrategyScores {
  const nested = rec(source, "metrics");
  const get = <T,>(f: (r: Record<string, unknown>, k: string) => T | null, key: string): T | null => f(source, key) ?? (nested ? f(nested, key) : null);
  const passed = source["passed"];
  return {
    titleScore: get(num, "title_score"),
    hookVerdict: get(num, "hook_verdict"),
    hookBand: get(str, "hook_band"),
    hookWeakest: get(str, "hook_weakest"),
    passed: typeof passed === "boolean" ? passed : null,
  };
}

export function loadStrategy(jobDir: string): StrategyView {
  const raw = readJsonObject(path.join(jobDir, "00-source", "strategy.json"));
  let card: Parsed<StrategyCard>;
  if (raw.status !== "ok") card = raw;
  else {
    const r = raw.data;
    card = {
      status: "ok",
      data: {
        viewer: str(r, "viewer"),
        problem: str(r, "viewer_problem"),
        whyNow: str(r, "why_watch_now"),
        promise: str(r, "promise"),
        hook: str(r, "hook"),
        title: str(r, "title"),
        titleCandidates: strList(r, "title_candidates") ?? [],
        thumbnailText: str(r, "thumbnail_text"),
        thumbnailConcept: str(r, "thumbnail_concept"),
        descriptionOpening: str(r, "description_opening"),
        payoff: str(r, "payoff"),
      },
    };
  }
  const report = readJsonObject(path.join(jobDir, "05-exports", "strategy_ok.json"));
  let scores: StrategyScores | null = report.status === "ok" ? pickScores(report.data) : null;
  if (!scores) {
    const receipt = readJsonObject(path.join(jobDir, "receipts", "strategy_ok.json"));
    if (receipt.status === "ok" && isRecord(receipt.data)) scores = pickScores(receipt.data);
  }
  return { card, scores, outline: readText(path.join(jobDir, "00-source", "outline.md")) };
}
