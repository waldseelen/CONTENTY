import { Badge, type Tone } from "@/components/Badge";
import { ConfigError } from "@/components/ConfigError";
import { limitText } from "@/lib/format";
import { loadConfig } from "@/lib/config";

export const dynamic = "force-dynamic";
export const metadata = { title: "Platforms" };

function confidenceTone(c: string): Tone {
  return c === "high" ? "success" : c === "medium" ? "warning" : c === "low" ? "danger" : "neutral";
}

export default function PlatformsPage(): React.JSX.Element {
  const config = loadConfig();
  if (!config.ok) return <ConfigError reason={config.reason} />;
  const targets = [...config.platforms.targets.values()];
  return (
    <div className="page page-wide">
      <header className="page-head">
        <h1 className="h-page">Platforms</h1>
        <p className="subtle">What the factory can make. Limits come from templates/factory/platforms.json.</p>
      </header>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr><th>Target</th><th>Shape</th><th>Max length</th><th>Title</th><th>Caption</th><th>Upload</th><th>Confidence</th></tr>
          </thead>
          <tbody>
            {targets.map((t) => (
              <tr key={t.id}>
                <td><span className="cell-strong">{t.label}</span><br /><span className="mono subtle">{t.id}</span></td>
                <td className="mono">{t.aspect}{t.width && t.height ? ` ${t.width}x${t.height}` : ""}</td>
                <td className="mono">{limitText(t.maxSeconds, "s")}</td>
                <td className="mono">{limitText(t.titleMax, "chars")}</td>
                <td className="mono">{limitText(t.captionMax, "chars")}</td>
                <td>{t.upload === "api" ? <Badge tone="accent">private draft</Badge> : <Badge>manual pack</Badge>}</td>
                <td><Badge tone={confidenceTone(t.confidence)}>{t.confidence || "-"}</Badge><br /><span className="subtle">{t.note}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
