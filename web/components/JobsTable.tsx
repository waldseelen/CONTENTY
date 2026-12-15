import Link from "next/link";
import { Badge } from "./Badge";
import { StageSegments } from "./StageRail";
import { fmtTime } from "@/lib/format";
import { targetLabel, type Config } from "@/lib/config";
import { progress, type JobRow } from "@/lib/studio";

type Ok = Extract<Config, { ok: true }>;

export function JobsTable({ rows, config }: { rows: JobRow[]; config: Ok }): React.JSX.Element {
  return (
    <div className="table-wrap">
      <table className="table table-stack">
        <thead>
          <tr>
            <th>Topic</th>
            <th>Channel</th>
            <th className="hide-sm">Source</th>
            <th>Targets</th>
            <th>Stage</th>
            <th className="hide-sm">Updated</th>
            <th>Flags</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            if (row.status === "invalid") {
              return (
                <tr key={row.id}>
                  <td colSpan={6}><Link href={`/jobs/${encodeURIComponent(row.id)}`} className="mono">{row.id}</Link></td>
                  <td><Badge tone="danger" title={row.reason}>unreadable</Badge></td>
                </tr>
              );
            }
            const { state, rail, flags } = row;
            const { n, total } = progress(state);
            const current = rail.find((c) => c.status === "current");
            return (
              <tr key={state.id}>
                <td className="cell-topic"><Link href={`/jobs/${encodeURIComponent(state.id)}`}>{state.topic}</Link></td>
                <td><Link href={`/channels/${encodeURIComponent(state.channelId)}`} className="mono">{state.channelId}</Link></td>
                <td className="hide-sm">{config.flows.sources.get(state.format)?.label ?? state.format}</td>
                <td>
                  <span className="chips">
                    {state.targets.map((t, i) => <Badge key={t} tone={i === 0 ? "neutral" : "neutral"} title={t}>{targetLabel(config.platforms, t)}</Badge>)}
                  </span>
                </td>
                <td>
                  <div className="stage-cell">
                    <span className="mono">{`${n} / ${total}`}</span>
                    <StageSegments cells={rail} />
                    <span className="subtle hide-sm">{current?.label ?? (state.currentStage === "done" ? "Archived" : "Not started")}</span>
                  </div>
                </td>
                <td className="hide-sm mono subtle">{fmtTime(row.updatedAt)}</td>
                <td>
                  <span className="chips">
                    {flags.approved ? <Badge tone="success">approved</Badge> : null}
                    {flags.stale ? <Badge tone="warning">approval stale</Badge> : null}
                    {flags.uploadUnknown ? <Badge tone="danger">upload unknown</Badge> : null}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
