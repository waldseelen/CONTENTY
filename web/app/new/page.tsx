import { AutoForm } from "@/components/AutoForm";
import { Badge } from "@/components/Badge";
import { ConfigError } from "@/components/ConfigError";
import { CopyButton } from "@/components/CopyButton";
import { loadConfig } from "@/lib/config";
import { buildCommand, buildPrompt, defaultMaster, extraProblem, masterProblem, validate, type Selection } from "@/lib/new-job";
import { loadChannels } from "@/lib/studio";

export const dynamic = "force-dynamic";
export const metadata = { title: "New job" };

type Params = Promise<Record<string, string | string[] | undefined>>;

function list(v: string | string[] | undefined): string[] {
  return v === undefined ? [] : Array.isArray(v) ? v : [v];
}

export default async function NewPage({ searchParams }: { searchParams: Params }): Promise<React.JSX.Element> {
  const sp = await searchParams;
  const config = loadConfig();
  if (!config.ok) return <ConfigError reason={config.reason} />;
  const channels = loadChannels();
  const sourceIds = [...config.flows.sources.keys()];
  const channelId = list(sp["channel"])[0] ?? channels[0]?.id ?? "";
  const channel = channels.find((c) => c.id === channelId);
  const usable = sourceIds.filter((id) => id !== "faceless" || channel === undefined || channel.canFaceless);
  const source = list(sp["source"])[0] ?? usable[0] ?? sourceIds[0] ?? "";
  const master = list(sp["master"])[0] || defaultMaster(config, channel, source);
  const sel: Selection = { channel: channelId, source, master, extras: list(sp["extra"]), topic: list(sp["topic"])[0] ?? "" };
  const problems = validate(config, channels, sel);
  const ready = problems.length === 0;
  const command = ready ? buildCommand(sel) : "";
  const prompt = ready ? `${buildPrompt(config, sel)}\n\n${command}` : "";
  const targets = [...config.platforms.targets.values()];

  return (
    <div className="page">
      <header className="page-head">
        <h1 className="h-page">New job</h1>
        <p className="subtle">Builds the command. Nothing here runs it.</p>
      </header>
      {channels.length === 0 ? <p className="subtle">No channel exists yet. Add one with the onboarding first.</p> : (
        <AutoForm>
          <div className="form-grid">
            <label className="field-label" htmlFor="channel">Channel</label>
            <select id="channel" name="channel" className="input" defaultValue={channelId}>
              {channels.map((c) => <option key={c.id} value={c.id}>{c.displayName} ({c.id})</option>)}
            </select>
            <label className="field-label" htmlFor="source">Source</label>
            <select id="source" name="source" className="input" defaultValue={source}>
              {sourceIds.map((id) => (
                <option key={id} value={id} disabled={id === "faceless" && channel !== undefined && !channel.canFaceless}>
                  {config.flows.sources.get(id)?.label ?? id}{id === "faceless" && channel !== undefined && !channel.canFaceless ? " (channel has no tts)" : ""}
                </option>
              ))}
            </select>
            <label className="field-label" htmlFor="master">Master target</label>
            <select id="master" name="master" className="input" defaultValue={master}>
              {targets.map((t) => {
                const why = masterProblem(config, channel, source, t.id);
                return <option key={t.id} value={t.id} disabled={why !== null && t.id !== master}>{t.label}{why ? ` (${why.code})` : ""}</option>;
              })}
            </select>
            <span className="field-label">Extra targets</span>
            <div className="checks">
              {targets.map((t) => {
                const why = extraProblem(config, t.id);
                const isMaster = t.id === master;
                return (
                  <label key={t.id} className={`check${why || isMaster ? " check-off" : ""}`}>
                    <input type="checkbox" name="extra" value={t.id} defaultChecked={sel.extras.includes(t.id)} disabled={(why !== null || isMaster) && !sel.extras.includes(t.id)} />
                    <span>{t.label}</span>
                    <span className="mono subtle">{t.id}</span>
                  </label>
                );
              })}
            </div>
            <label className="field-label" htmlFor="topic">Topic</label>
            <input id="topic" name="topic" type="text" className="input" defaultValue={sel.topic} autoComplete="off" />
          </div>
        </AutoForm>
      )}
      {problems.length > 0 && channels.length > 0 ? (
        <ul className="problems" aria-live="polite">
          {problems.map((p) => <li key={`${p.code}-${p.message}`}><Badge tone="warning">{p.code}</Badge> {p.message}</li>)}
        </ul>
      ) : null}
      {ready ? (
        <>
          <section className="section">
            <h2 className="h-section">Command</h2>
            <div className="cmd-row"><code className="cmd">{command}</code><CopyButton text={command} /></div>
          </section>
          <section className="section">
            <h2 className="h-section">Prompt for Claude Code</h2>
            <pre className="pre pre-wrap">{prompt}</pre>
            <CopyButton text={prompt} label="Copy prompt" />
          </section>
        </>
      ) : null}
    </div>
  );
}
