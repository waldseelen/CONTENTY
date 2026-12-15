import Link from "next/link";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { Badge } from "@/components/Badge";
import { ConfigError } from "@/components/ConfigError";
import { StageList } from "@/components/StageRail";
import { Tabs } from "@/components/Tabs";
import { Checks } from "@/components/job/Checks";
import { Files } from "@/components/job/Files";
import { listNotes, loadTextFile } from "@/lib/textfile";
import { Outputs } from "@/components/job/Outputs";
import { Overview } from "@/components/job/Overview";
import { Strategy } from "@/components/job/Strategy";
import { loadOutputs } from "@/lib/artifacts";
import { findContactSheet, loadReceipts, loadReports } from "@/lib/checks";
import { targetLabel, loadConfig } from "@/lib/config";
import { listTree } from "@/lib/filetree";
import { loadJob } from "@/lib/job";
import { loadStrategy } from "@/lib/strategy";
import { Review } from "@/components/job/Review";
import { loadReview, saveReview } from "@/lib/review-store";
import type { SaveResult } from "@/lib/review";

export const dynamic = "force-dynamic";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "strategy", label: "Strategy" },
  { id: "outputs", label: "Outputs" },
  { id: "review", label: "Review" },
  { id: "checks", label: "Checks" },
  { id: "files", label: "Files" },
];

type Props = { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> };

export async function generateMetadata({ params }: Props): Promise<{ title: string }> {
  const { id } = await params;
  return { title: decodeURIComponent(id) };
}

export default async function JobPage({ params, searchParams }: Props): Promise<React.JSX.Element> {
  const { id: rawId } = await params;
  const sp = await searchParams;
  const id = decodeURIComponent(rawId);
  const config = loadConfig();
  if (!config.ok) return <ConfigError reason={config.reason} />;
  const loaded = loadJob(id, config);
  if (loaded.status === "missing") notFound();
  if (loaded.status === "invalid") {
    return (
      <div className="page">
        <h1 className="h-page mono">{id}</h1>
        <p className="subtle">state.json is not readable: {loaded.reason}.</p>
      </div>
    );
  }
  const job = loaded.data;
  const one = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);
  const tabParam = one(sp["tab"]);
  const fileParam = one(sp["file"]);
  const tab = TABS.find((t) => t.id === tabParam)?.id ?? "overview";
  const source = config.flows.sources.get(job.state.format);
  const stageLabel = (s: string): string => config.flows.stages.get(s)?.label ?? s;
  const outputs = tab === "overview" || tab === "outputs" ? loadOutputs(job.dir) : null;
  const review = tab === "review" ? loadReview(id, one(sp["history"])) : null;
  async function recordFeedback(input: unknown): Promise<SaveResult> {
    "use server";
    const request = await headers();
    const host = request.get("host");
    if (!host || !/^(127\.0\.0\.1|localhost)(:\d+)?$/i.test(host) || request.get("origin") !== "http://" + host) {
      return { status: "error", code: "INVALID", message: "Open the local studio to save feedback." };
    }
    return saveReview(id, input);
  }

  return (
    <div className="page page-wide">
      <header className="page-head">
        <h1 className="h-page">{job.state.topic}</h1>
        <p className="meta">
          <Link href={`/channels/${encodeURIComponent(job.state.channelId)}`} className="mono">{job.state.channelId}</Link>
          <span className="subtle">{source?.label ?? job.state.format}</span>
          <span className="chips">{job.state.targets.map((t) => <Badge key={t} title={t}>{targetLabel(config.platforms, t)}</Badge>)}</span>
          <span className="chips">
            {job.flags.approved ? <Badge tone="success">approved</Badge> : null}
            {job.flags.stale ? <Badge tone="warning">approval stale</Badge> : null}
            {job.flags.uploadUnknown ? <Badge tone="danger">upload outcome unknown</Badge> : null}
          </span>
          <span className="mono subtle">{job.id}</span>
        </p>
      </header>
      {tab !== "review" && <StageList cells={job.rail} />}
      <Tabs base={`/jobs/${encodeURIComponent(job.id)}`} tabs={TABS} active={tab} />
      {tab === "overview" && outputs ? <Overview job={job} outputs={outputs} notes={listNotes(job.dir)} /> : null}
      {tab === "strategy" ? <Strategy view={loadStrategy(job.dir)} /> : null}
      {tab === "outputs" && outputs ? <Outputs view={outputs} jobId={job.id} config={config} /> : null}
      {tab === "review" && (review
        ? <Review key={id} jobId={id} data={review} initialFile={fileParam} saveAction={recordFeedback} />
        : <p role="alert">Review unavailable. Check the job ID and studio folders.</p>)}
      {tab === "checks" ? <Checks receipts={loadReceipts(job.dir, job.state.flow)} reports={loadReports(job.dir)} contact={findContactSheet(job.dir)} jobId={job.id} stageLabel={stageLabel} /> : null}
      {tab === "files" ? <Files tree={listTree(job.dir)} jobId={job.id} file={fileParam ? loadTextFile(job.dir, fileParam) : null} raw={one(sp["view"]) === "raw"} /> : null}
    </div>
  );
}
