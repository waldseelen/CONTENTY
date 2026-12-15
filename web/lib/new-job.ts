// /new: validity rules of SPEC 9 applied to a selection, and the exact command text. Executes nothing.
import { DEFAULT_TARGET, type Config, type Target } from "./config";
import type { Channel } from "./studio";

export type Selection = { channel: string; source: string; master: string; extras: string[]; topic: string };
export type Problem = { code: string; message: string };

type Ok = Extract<Config, { ok: true }>;

function orientation(t: Target): "landscape" | "portrait" | "square" | null {
  if (t.width === null || t.height === null) return null;
  return t.width > t.height ? "landscape" : t.width < t.height ? "portrait" : "square";
}

function channelOrientation(c: Channel): "landscape" | "portrait" | "square" | null {
  if (c.videoWidth === null || c.videoHeight === null) return null;
  return c.videoWidth > c.videoHeight ? "landscape" : c.videoWidth < c.videoHeight ? "portrait" : "square";
}

/** Why `id` cannot be the master for this channel and source, or null when it can. */
export function masterProblem(config: Ok, channel: Channel | undefined, source: string, id: string): Problem | null {
  const t = config.platforms.targets.get(id);
  if (!t) return { code: "TARGET_UNKNOWN", message: `${id} is not in platforms.json.` };
  if (t.format === "clip") return { code: "TARGET_MASTER_CLIP", message: `${t.label} keeps the source shape and cannot be the master.` };
  const liveSource = source === "live";
  if (liveSource && t.format !== "live") return { code: "TARGET_LIVE_MASTER", message: "A live source needs a live master target." };
  if (!liveSource && t.format === "live") return { code: "TARGET_LIVE_SOURCE", message: `${t.label} is valid only for a live source.` };
  const co = channel ? channelOrientation(channel) : null;
  const to = orientation(t);
  if (co && to && co !== to) return { code: "TARGET_ASPECT_MISMATCH", message: `${t.label} is ${to}; the channel lock renders ${co} (${channel?.video}).` };
  return null;
}

export function extraProblem(config: Ok, id: string): Problem | null {
  const t = config.platforms.targets.get(id);
  if (!t) return { code: "TARGET_UNKNOWN", message: `${id} is not in platforms.json.` };
  if (t.format !== "short" && t.format !== "clip") return { code: "TARGET_EXTRA_FORMAT", message: `${t.label} is not a short or clip; extra targets must be.` };
  return null;
}

export function validate(config: Ok, channels: Channel[], sel: Selection): Problem[] {
  const out: Problem[] = [];
  const channel = channels.find((c) => c.id === sel.channel);
  if (!channel) out.push({ code: "CHANNEL_UNKNOWN", message: "Pick a channel." });
  if (!config.flows.sources.has(sel.source)) out.push({ code: "SOURCE_UNKNOWN", message: `${sel.source} is not a source in flows.json.` });
  if (channel && sel.source === "faceless" && !channel.canFaceless) out.push({ code: "CHANNEL_NO_TTS", message: "This channel has no tts block, so it cannot open faceless jobs." });
  const m = masterProblem(config, channel, sel.source, sel.master);
  if (m) out.push(m);
  for (const e of sel.extras) {
    if (e === sel.master) out.push({ code: "TARGET_DUPLICATE", message: `${e} is already the master.` });
    const p = extraProblem(config, e);
    if (p) out.push(p);
  }
  if (sel.topic.trim() === "") out.push({ code: "TOPIC_EMPTY", message: "Write a topic." });
  return out;
}

export function defaultMaster(config: Ok, channel: Channel | undefined, source: string): string {
  if (source !== "live" && config.platforms.targets.has(DEFAULT_TARGET) && !masterProblem(config, channel, source, DEFAULT_TARGET)) return DEFAULT_TARGET;
  for (const id of config.platforms.targets.keys()) if (!masterProblem(config, channel, source, id)) return id;
  return DEFAULT_TARGET;
}

function quote(s: string): string {
  return `"${s.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

export function buildCommand(sel: Selection): string {
  const parts = ["python scripts/factory.py new", `--channel ${sel.channel}`, `--format ${sel.source}`, `--target ${sel.master}`];
  for (const e of sel.extras) parts.push(`--target ${e}`);
  parts.push(`--topic ${quote(sel.topic.trim())}`);
  return parts.join(" ");
}

export function buildPrompt(config: Ok, sel: Selection): string {
  const label = (id: string): string => config.platforms.targets.get(id)?.label ?? id;
  const sourceLabel = config.flows.sources.get(sel.source)?.label ?? sel.source;
  const extras = sel.extras.length ? ` Extra outputs: ${sel.extras.map(label).join(", ")}; write 00-source/clips.json after the master is rendered.` : "";
  return `NEW ${sel.channel} ${sel.topic.trim()}\n\nSource: ${sourceLabel}. Master target: ${label(sel.master)}.${extras}\nOpen the job with the command below, write 00-source/strategy.json, run through the strategy stage, then show me the title, hook and thumbnail idea and stop.`;
}
