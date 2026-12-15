import Link from "next/link";
import { CopyButton } from "../CopyButton";
import { ImagePreview, VideoPlayer } from "../Player";
import { fmtBytes, fmtDuration } from "@/lib/format";
import { OUTPUTS_STAGE } from "@/lib/config";
import type { JobView } from "@/lib/job";
import { pickMaster, type OutputsView } from "@/lib/artifacts";


function nextStep(job: JobView): { text: string; approve: boolean } {
  const cur = job.state.currentStage;
  const flags = job.flags;
  const next = job.rail.find((c) => c.isNext);
  const needsApproval = cur === OUTPUTS_STAGE && (!flags.approved || flags.stale);
  if (flags.uploadUnknown) {
    return { text: "A previous upload attempt may have reached YouTube. A human checks YouTube Studio, then deletes 05-exports/upload_attempt.json to retry. The engine never retries on its own.", approve: false };
  }
  if (cur === "done") return { text: "This job is archived.", approve: false };
  if (needsApproval) {
    const stale = flags.stale ? " The approval no longer matches the current artifact list, so it must be given again." : "";
    return { text: `A human must watch the video and approve it.${stale}`, approve: true };
  }
  if (next) return { text: next.what ? `${next.label}: ${next.what}` : next.label, approve: false };
  return { text: "Every stage in this flow has passed.", approve: false };
}

export function Overview({ job, outputs, notes }: { job: JobView; outputs: OutputsView; notes: string[] }): React.JSX.Element {
  const step = nextStep(job);
  const master = pickMaster(outputs, job.dir);
  const command = `python scripts/factory.py approve ${job.id}`;
  return (
    <div className="stack">
      <section className="section">
        <h2 className="h-section">Next step</h2>
        <p>{step.text}</p>
        {step.approve ? (
          <div className="cmd-row">
            <code className="cmd">{command}</code>
            <CopyButton text={command} />
          </div>
        ) : null}
        {step.approve ? <p className="subtle">This viewer never runs commands. Copy it into a terminal.</p> : null}
      </section>
      {notes.length > 0 ? (
        <section className="section">
          <h2 className="h-section">Notes to read</h2>
          <ul className="files">
            {notes.map((rel) => (
              <li key={rel}>
                <Link href={`/jobs/${encodeURIComponent(job.id)}?tab=files&file=${encodeURIComponent(rel)}&view=preview`} className="mono">{rel}</Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section className="section">
        <h2 className="h-section">Master</h2>
        {master.videoPath || master.thumbPath ? (
          <div className="media-pair">
            {master.videoPath ? (
              <figure className="figure">
                <VideoPlayer jobId={job.id} rel={master.videoPath} label="Master video" />
                <figcaption className="subtle mono">{[master.videoPath, master.durationS !== null ? fmtDuration(master.durationS) : null, master.bytes !== null ? fmtBytes(master.bytes) : null].filter(Boolean).join("  ")}</figcaption>
              </figure>
            ) : null}
            {master.thumbPath ? (
              <figure className="figure figure-thumb">
                <ImagePreview jobId={job.id} rel={master.thumbPath} alt="Master thumbnail" />
                <figcaption className="subtle mono">{master.thumbPath}</figcaption>
              </figure>
            ) : null}
          </div>
        ) : (
          <p className="subtle">No master video or thumbnail yet.</p>
        )}
      </section>
    </div>
  );
}
