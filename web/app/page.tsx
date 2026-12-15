import Link from "next/link";
import { ConfigError } from "@/components/ConfigError";
import { CopyButton } from "@/components/CopyButton";
import { JobsTable } from "@/components/JobsTable";
import { Markdown } from "@/components/Markdown";
import { Tabs } from "@/components/Tabs";
import { Badge } from "@/components/Badge";
import { loadConfig } from "@/lib/config";
import { isDone, loadChannels, loadJobRows, loadProfile } from "@/lib/studio";

export const dynamic = "force-dynamic";

type Params = Promise<Record<string, string | string[] | undefined>>;

function one(v: string | string[] | undefined): string {
  return (Array.isArray(v) ? v[0] : v) ?? "";
}

function href(channel: string, state: string): string {
  const q = new URLSearchParams();
  if (channel) q.set("channel", channel);
  if (state && state !== "all") q.set("state", state);
  const s = q.toString();
  return s ? `/?${s}` : "/";
}

export default async function StudioPage({ searchParams }: { searchParams: Params }): Promise<React.JSX.Element> {
  const sp = await searchParams;
  const config = loadConfig();
  if (!config.ok) return <ConfigError reason={config.reason} />;
  const tab = one(sp["tab"]) === "profile" ? "profile" : "jobs";
  const channelFilter = one(sp["channel"]);
  const stateRaw = one(sp["state"]);
  const stateFilter = stateRaw === "open" || stateRaw === "done" ? stateRaw : "all";
  const profile = loadProfile();
  const channels = loadChannels();
  const all = loadJobRows(config);
  const rows = all.filter((r) => {
    if (r.status === "invalid") return channelFilter === "" && stateFilter === "all";
    if (channelFilter && r.state.channelId !== channelFilter) return false;
    if (stateFilter === "open") return !isDone(r.state);
    if (stateFilter === "done") return isDone(r.state);
    return true;
  });

  if (!profile.present && channels.length === 0 && all.length === 0) {
    const cmd = "python scripts/factory.py init";
    return (
      <div className="page">
        <h1 className="h-page">Studio</h1>
        <p>No studio found. Run the onboarding to create one.</p>
        <div className="cmd-row"><code className="cmd">{cmd}</code><CopyButton text={cmd} /></div>
      </div>
    );
  }

  return (
    <div className="page page-wide">
      <header className="page-head">
        <h1 className="h-page">Studio</h1>
        <p className="subtle">{profile.name ? profile.name : profile.present ? "Profile present" : "No profile yet"}</p>
      </header>
      <Tabs base="/" active={tab} tabs={[{ id: "jobs", label: "Jobs" }, { id: "profile", label: "Profile" }]} />
      {tab === "profile" ? (
        <section className="section">
          {profile.present ? <Markdown source={profile.markdown} /> : <p className="subtle">PROFILE.md does not exist yet.</p>}
        </section>
      ) : (
        <>
          <section className="section">
            <h2 className="h-section">Channels</h2>
            {channels.length === 0 ? <p className="subtle">No channel yet. Add one with the onboarding.</p> : (
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th>Id</th><th>Name</th><th className="hide-sm">Language</th><th className="hide-sm">Video</th><th>Faceless</th></tr></thead>
                  <tbody>
                    {channels.map((c) => (
                      <tr key={c.id}>
                        <td><Link href={`/channels/${c.id}`} className="mono">{c.id}</Link></td>
                        <td>{c.displayName}</td>
                        <td className="mono hide-sm">{c.lang || "-"}</td>
                        <td className="mono subtle hide-sm">{c.video || "-"}</td>
                        <td>{c.canFaceless ? <Badge tone="success">yes</Badge> : <Badge>recorded only</Badge>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="section">
            <div className="section-head">
              <h2 className="h-section">Jobs</h2>
              <div className="filters" role="group" aria-label="Filters">
                <Link href={href("", stateFilter)} className="chip" aria-current={channelFilter === "" ? "true" : undefined}>All channels</Link>
                {channels.map((c) => <Link key={c.id} href={href(c.id, stateFilter)} className="chip mono" aria-current={channelFilter === c.id ? "true" : undefined}>{c.id}</Link>)}
                <span className="filter-sep" aria-hidden="true" />
                {(["all", "open", "done"] as const).map((s) => <Link key={s} href={href(channelFilter, s)} className="chip" aria-current={stateFilter === s ? "true" : undefined}>{s === "all" ? "Any state" : s === "open" ? "Open" : "Done"}</Link>)}
              </div>
            </div>
            {rows.length === 0 ? <p className="subtle">No job matches these filters.</p> : <JobsTable rows={rows} config={config} />}
          </section>
        </>
      )}
    </div>
  );
}
