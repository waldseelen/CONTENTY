import { Badge, type Tone } from "../Badge";
import { ImagePreview } from "../Player";
import { KeyValue } from "../KeyValue";
import { fmtTime, shortHash } from "@/lib/format";
import type { ReceiptRow, ReportRow } from "@/lib/checks";

function verdictTone(v: string): Tone {
  return v === "PASS" ? "success" : v === "FAIL" ? "danger" : "warning";
}

export function Checks({ receipts, reports, contact, jobId, stageLabel }: { receipts: ReceiptRow[]; reports: ReportRow[]; contact: string | null; jobId: string; stageLabel: (s: string) => string }): React.JSX.Element {
  return (
    <div className="stack">
      <section className="section">
        <h2 className="h-section">Receipts</h2>
        {receipts.length === 0 ? <p className="subtle">No stage has recorded a receipt yet.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Stage</th><th>Verdict</th><th>Recorded</th><th>Artifact</th></tr></thead>
              <tbody>
                {receipts.map((r) => (
                  <tr key={r.stage}>
                    <td>{stageLabel(r.stage)} <span className="subtle mono">{r.stage}</span></td>
                    <td><Badge tone={verdictTone(r.verdict)}>{r.verdict}</Badge></td>
                    <td className="mono subtle">{fmtTime(r.recordedAt)}</td>
                    <td className="mono subtle">{shortHash(r.artifactSha)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {contact ? (
        <section className="section">
          <h2 className="h-section">QC contact sheet</h2>
          <ImagePreview jobId={jobId} rel={contact} alt="QC contact sheet" />
        </section>
      ) : null}
      <section className="section">
        <h2 className="h-section">Reports</h2>
        {reports.length === 0 ? <p className="subtle">05-exports has no JSON reports yet.</p> : reports.map((r) => (
          <div key={r.name} className="report">
            <h3 className="h-sub mono">{r.name}</h3>
            {r.value.status === "ok" ? <KeyValue value={r.value.data} /> : <p className="subtle">{r.value.status === "invalid" ? r.value.reason : "missing"}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}
