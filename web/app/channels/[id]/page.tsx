import { notFound } from "next/navigation";
import { Badge } from "@/components/Badge";
import { KeyValue } from "@/components/KeyValue";
import { Markdown } from "@/components/Markdown";
import { loadChannelDetail } from "@/lib/studio";

export const dynamic = "force-dynamic";

export default async function ChannelPage({ params }: { params: Promise<{ id: string }> }): Promise<React.JSX.Element> {
  const { id } = await params;
  const detail = loadChannelDetail(decodeURIComponent(id));
  if (detail.status === "missing") notFound();
  if (detail.status === "invalid") {
    return <div className="page"><h1 className="h-page mono">{id}</h1><p className="subtle">channel.json is not readable: {detail.reason}.</p></div>;
  }
  const { channel, lock, channelMd, strategyMd } = detail.data;
  return (
    <div className="page">
      <header className="page-head">
        <h1 className="h-page">{channel.displayName}</h1>
        <p className="meta"><span className="mono">{channel.id}</span>{channel.canFaceless ? <Badge tone="success">faceless ready</Badge> : <Badge>recorded only</Badge>}</p>
      </header>
      <section className="section">
        <h2 className="h-section">Channel lock</h2>
        <KeyValue value={lock} />
      </section>
      <section className="section">
        <h2 className="h-section">CHANNEL.md</h2>
        {channelMd.status === "ok" ? <Markdown source={channelMd.data} /> : <p className="subtle">CHANNEL.md is not written yet.</p>}
      </section>
      <section className="section">
        <h2 className="h-section">STRATEGY.md</h2>
        {strategyMd.status === "ok" ? <Markdown source={strategyMd.data} /> : <p className="subtle">STRATEGY.md is not written yet.</p>}
      </section>
    </div>
  );
}
