import { Check } from "lucide-react";
import { fmtTime } from "@/lib/format";
import type { StageCell } from "@/lib/job-state";

const STATUS_TEXT: Record<StageCell["status"], string> = { passed: "passed", current: "current", pending: "pending", failed: "failed" };

/** Compact segmented rail for table rows. */
export function StageSegments({ cells }: { cells: StageCell[] }): React.JSX.Element {
  return (
    <ol className="segs">
      {cells.map((c) => (
        <li key={c.name} className={`seg seg-${c.status}`} title={`${c.label}: ${STATUS_TEXT[c.status]}`}>
          <span className="sr-only">{`${c.label}: ${STATUS_TEXT[c.status]}`}</span>
        </li>
      ))}
    </ol>
  );
}

/** Full rail for the job page: label, one-line what, status and time. */
export function StageList({ cells }: { cells: StageCell[] }): React.JSX.Element {
  return (
    <ol className="stages">
      {cells.map((c, i) => (
        <li key={c.name} className={`stage stage-${c.status}`} aria-current={c.status === "current" ? "step" : undefined}>
          <span className="stage-mark" aria-hidden="true">
            {c.status === "passed" || c.status === "current" ? <Check size={12} /> : i + 1}
          </span>
          <span className="stage-body">
            <span className="stage-label">{c.label}</span>
            <span className="stage-what">{c.what}</span>
          </span>
          <span className="stage-state">
            <span>{c.status === "pending" && c.isNext ? "next" : STATUS_TEXT[c.status]}</span>
            {c.at ? <time className="mono subtle">{fmtTime(c.at)}</time> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}
