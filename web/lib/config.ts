// flows.json and platforms.json: the single owners of stage order and target limits. Never hardcoded elsewhere.
import path from "node:path";
import { factoryTemplatesDir } from "./paths";
import { isRecord, num, readJsonObject, rec, str, strList, type Parsed } from "./parse";

export type StageInfo = { label: string; what: string };
export type SourceFlow = { label: string; stages: string[] };
export type Flows = { sources: Map<string, SourceFlow>; stages: Map<string, StageInfo> };

export type Target = {
  id: string;
  platform: string;
  format: string;
  label: string;
  aspect: string;
  width: number | null;
  height: number | null;
  maxSeconds: number | null;
  titleMax: number | null;
  captionMax: number | null;
  upload: string;
  confidence: string;
  note: string;
};
export type Platforms = { formats: Map<string, string>; targets: Map<string, Target> };

export type Config = { ok: true; flows: Flows; platforms: Platforms } | { ok: false; reason: string };

function parseFlows(raw: Record<string, unknown>): Parsed<Flows> {
  const sourcesRaw = rec(raw, "sources");
  const stagesRaw = rec(raw, "stages");
  if (!sourcesRaw || !stagesRaw) return { status: "invalid", reason: "flows.json needs `sources` and `stages`" };
  const sources = new Map<string, SourceFlow>();
  for (const [id, v] of Object.entries(sourcesRaw)) {
    if (!isRecord(v)) return { status: "invalid", reason: `source ${id} is not an object` };
    const stages = strList(v, "stages");
    if (!stages) return { status: "invalid", reason: `source ${id} has no stage list` };
    sources.set(id, { label: str(v, "label") ?? id, stages });
  }
  const stages = new Map<string, StageInfo>();
  for (const [id, v] of Object.entries(stagesRaw)) {
    if (!isRecord(v)) return { status: "invalid", reason: `stage ${id} is not an object` };
    stages.set(id, { label: str(v, "label") ?? id, what: str(v, "what") ?? "" });
  }
  return { status: "ok", data: { sources, stages } };
}

function parsePlatforms(raw: Record<string, unknown>): Parsed<Platforms> {
  const targetsRaw = rec(raw, "targets");
  if (!targetsRaw) return { status: "invalid", reason: "platforms.json needs `targets`" };
  const formats = new Map<string, string>();
  const formatsRaw = rec(raw, "formats");
  if (formatsRaw) for (const [k, v] of Object.entries(formatsRaw)) if (typeof v === "string") formats.set(k, v);
  const targets = new Map<string, Target>();
  for (const [id, v] of Object.entries(targetsRaw)) {
    if (!isRecord(v)) return { status: "invalid", reason: `target ${id} is not an object` };
    targets.set(id, {
      id,
      platform: str(v, "platform") ?? id.split(":")[0] ?? id,
      format: str(v, "format") ?? id.split(":")[1] ?? "",
      label: str(v, "label") ?? id,
      aspect: str(v, "aspect") ?? "",
      width: num(v, "width"),
      height: num(v, "height"),
      maxSeconds: num(v, "max_seconds"),
      titleMax: num(v, "title_max"),
      captionMax: num(v, "caption_max"),
      upload: str(v, "upload") ?? "",
      confidence: str(v, "confidence") ?? "",
      note: str(v, "note") ?? "",
    });
  }
  return { status: "ok", data: { formats, targets } };
}

export function loadConfig(): Config {
  const dir = factoryTemplatesDir();
  const rawFlows = readJsonObject(path.join(dir, "flows.json"));
  if (rawFlows.status !== "ok") return { ok: false, reason: `templates/factory/flows.json: ${rawFlows.status}` };
  const rawPlatforms = readJsonObject(path.join(dir, "platforms.json"));
  if (rawPlatforms.status !== "ok") return { ok: false, reason: `templates/factory/platforms.json: ${rawPlatforms.status}` };
  const flows = parseFlows(rawFlows.data);
  if (flows.status !== "ok") return { ok: false, reason: flows.status === "invalid" ? flows.reason : "flows.json missing" };
  const platforms = parsePlatforms(rawPlatforms.data);
  if (platforms.status !== "ok") return { ok: false, reason: platforms.status === "invalid" ? platforms.reason : "platforms.json missing" };
  return { ok: true, flows: flows.data, platforms: platforms.data };
}

export function targetLabel(platforms: Platforms, id: string): string {
  return platforms.targets.get(id)?.label ?? id;
}

// Stages the spec itself names with a special meaning; everything else is labelled from flows.json.
export const OUTPUTS_STAGE = "targets_ok";
export const DEFAULT_TARGET = "youtube:long";
