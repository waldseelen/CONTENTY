import { Badge } from "../Badge";
import { ImagePreview, VideoPlayer } from "../Player";
import { Markdown } from "../Markdown";
import { fmtBytes, fmtDuration, limitText } from "@/lib/format";
import { OUTPUTS_STAGE, targetLabel, type Config } from "@/lib/config";
import { groupByTarget, type Artifact, type OutputsView } from "@/lib/artifacts";
import { jobFileUrl } from "@/lib/paths";

type Ok = Extract<Config, { ok: true }>;

function Limit({ label, used, max, unit }: { label: string; used: number | null; max: number | null; unit: string }): React.JSX.Element {
  const over = used !== null && max !== null && used > max;
  return (
    <div className="field">
      <dt>{label}</dt>
      <dd>
        <span className="mono">{used === null ? "-" : used}</span>
        <span className="subtle">{` / ${limitText(max, unit)}`}</span> {over ? <Badge tone="danger">over limit</Badge> : null}
      </dd>
    </div>
  );
}

function ArtifactView({ a, jobId, config }: { a: Artifact; jobId: string; config: Ok }): React.JSX.Element {
  const target = config.platforms.targets.get(a.target);
  const meta = [a.path ?? a.rawPath, a.width && a.height ? `${a.width}x${a.height}` : null, a.durationS !== null ? fmtDuration(a.durationS) : null, fmtBytes(a.bytes)].filter(Boolean).join("  ");
  return (
    <article className="output">
      <header className="output-head">
        <span className="output-id">{a.clip?.title ?? a.id}</span>
        <Badge>{a.role || a.kind}</Badge>
      </header>
      {a.path === null ? <p className="subtle">Path rejected: {a.rawPath}</p> : null}
      {a.path !== null && a.kind === "video" ? <VideoPlayer jobId={jobId} rel={a.path} label={a.id} /> : null}
      {a.path !== null && a.kind === "image" ? <ImagePreview jobId={jobId} rel={a.path} alt={a.id} /> : null}
      {a.kind === "text" && a.text !== null ? (a.path?.endsWith(".md") ? <Markdown source={a.text} /> : <pre className="pre">{a.text}</pre>) : null}
      {a.path !== null && a.kind === "other" ? <a href={jobFileUrl(jobId, a.path)}>Open file</a> : null}
      <p className="subtle mono">{meta}</p>
      {a.clip ? (
        <dl className="fields">
          <Limit label="Duration" used={a.durationS !== null ? Math.round(a.durationS * 10) / 10 : a.clip.start !== null && a.clip.end !== null ? a.clip.end - a.clip.start : null} max={target?.maxSeconds ?? null} unit="s" />
          <Limit label="Caption" used={a.clip.caption === null ? null : [...a.clip.caption].length} max={target?.captionMax ?? null} unit="chars" />
          {a.clip.title !== null ? <Limit label="Title" used={[...a.clip.title].length} max={target?.titleMax ?? null} unit="chars" /> : null}
          {a.clip.caption ? <div className="field"><dt>Caption text</dt><dd>{a.clip.caption}</dd></div> : null}
          {a.clip.why ? <div className="field"><dt>Why</dt><dd>{a.clip.why}</dd></div> : null}
          {a.clip.start !== null && a.clip.end !== null ? <div className="field"><dt>Cut</dt><dd className="mono">{`${a.clip.start}s to ${a.clip.end}s of the master`}</dd></div> : null}
        </dl>
      ) : null}
    </article>
  );
}

export function Outputs({ view, jobId, config }: { view: OutputsView; jobId: string; config: Ok }): React.JSX.Element {
  if (view.source !== "artifacts") {
    const stage = config.flows.stages.get(OUTPUTS_STAGE)?.label ?? OUTPUTS_STAGE;
    return (
      <section className="section">
        <h2 className="h-section">Outputs</h2>
        <p>{view.source === "invalid" ? `07-publish/artifacts.json is not readable: ${view.reason}.` : `The ${stage} stage has not run, so there is no artifact list.`} Known files are listed below.</p>
        {view.fallback.length === 0 ? <p className="subtle">Nothing has been produced yet.</p> : (
          <ul className="files">
            {view.fallback.map((f) => (
              <li key={f.rel}><a href={jobFileUrl(jobId, f.rel)} className="mono">{f.rel}</a><span className="subtle mono">{fmtBytes(f.bytes)}</span></li>
            ))}
          </ul>
        )}
      </section>
    );
  }
  const groups = groupByTarget(view.list.items);
  if (groups.size === 0) return <section className="section"><h2 className="h-section">Outputs</h2><p className="subtle">The artifact list is empty.</p></section>;
  return (
    <div className="stack">
      {[...groups.entries()].map(([target, items]) => (
        <section key={target} className="section">
          <h2 className="h-section">{target ? targetLabel(config.platforms, target) : "No target"} <span className="subtle mono">{target}</span></h2>
          <div className="outputs">
            {items.map((a) => <ArtifactView key={a.id} a={a} jobId={jobId} config={config} />)}
          </div>
        </section>
      ))}
    </div>
  );
}
