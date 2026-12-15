"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Clock3, MessageSquare, RotateCcw } from "lucide-react";
import { decisionKey, decisions, newestFirst, type ReviewData, type ReviewItem, type SaveResult, type Submission } from "@/lib/review";
import { Badge } from "../Badge";
import "./review.css";

type Props = {
  jobId: string;
  data: ReviewData;
  initialFile?: string;
  saveAction: (input: Submission) => Promise<SaveResult>;
};

function stamp(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return [Math.floor(seconds / 60), seconds % 60].map((n) => String(n).padStart(2, "0")).join(":")
    + "." + String(ms % 1000).padStart(3, "0");
}

type State = { status: "idle" | "saving" | "saved" } | { status: "error"; message: string };
type Draft = Omit<Submission, "id" | "target" | "revision">;
const blank: Draft = { decision: "comment", note: "", atMs: null, paragraph: null };

export function Review({ jobId, data, initialFile, saveAction }: Props): React.JSX.Element {
  const router = useRouter();
  const [selected, setSelected] = useState(() =>
    data.items.find((item) => item.rel === initialFile) ?? data.items[1] ?? data.items[0]);
  const [draft, setDraft] = useState<Draft>(blank);
  const [state, setState] = useState<State>({ status: "idle" });
  const [mediaError, setMediaError] = useState(false);
  const [ready, setReady] = useState(false);
  const [wholeFile, setWholeFile] = useState(false);
  const media = useRef<HTMLVideoElement | null>(null);
  const pending = useRef<Submission | null>(null);
  const inFlight = useRef(false);
  const [latest, setLatest] = useState<ReviewData["records"]>([]);
  if (!selected) return <p role="alert">No review item available.</p>;
  const item = selected;
  const current = data.items.find((candidate) => candidate.rel === item.rel);
  const stale = current?.revision !== item.revision;
  const busy = state.status === "saving";
  const timed = item.kind === "video" || item.kind === "audio";
  const src = "/media/jobs/" + encodeURIComponent(jobId) + "/" + item.rel.split("/").map(encodeURIComponent).join("/") + "?v=" + item.revision;
  const savedIds = new Set(data.records.map((entry) => entry.id));
  const recent = latest.filter((entry) => !savedIds.has(entry.id));
  const records = [...recent, ...data.records].sort(newestFirst).slice(0, Math.max(100, data.records.length));
  const cover = records.find((entry) => entry.decision === "thumbnail") ?? data.cover;
  const seen = new Set<string>();
  const dirty = draft.note.length > 0 || draft.decision !== "comment" || pending.current !== null;

  function update(change: Partial<Draft>): void {
    pending.current = null;
    setDraft((old) => ({ ...old, ...change }));
    setState({ status: "idle" });
  }

  function choose(next: ReviewItem): void {
    if (busy || (dirty && !window.confirm("Discard unsaved feedback and switch items?"))) return;
    update(blank);
    setWholeFile(false);
    if (next.revision !== item.revision) {
      setReady(false);
      setMediaError(false);
    }
    setSelected(next);
    const url = new URL(window.location.href);
    url.searchParams.set("file", next.rel);
    window.history.replaceState(null, "", url);
  }

  function anchor(): void {
    const player = media.current;
    if (player && ready) {
      player.pause();
      setWholeFile(false);
      update({ atMs: Math.round(player.currentTime * 1000) });
    }
  }

  async function submit(): Promise<void> {
    if (data.blocked || (stale && !pending.current) || inFlight.current) return;
    inFlight.current = true;
    const input = pending.current ?? { ...draft, target: item.rel, revision: item.revision, id: crypto.randomUUID() };
    pending.current = input;
    setState({ status: "saving" });
    try {
      const result = await saveAction(input);
      if (result.status === "error") {
        pending.current = null;
        setState(result);
        if (result.code === "STALE") router.refresh();
        return;
      }
      setLatest((prev) => [result.record, ...prev.filter((entry) => entry.id !== result.record.id)].slice(0, 100));
      pending.current = null;
      setDraft(blank);
      setWholeFile(false);
      setState({ status: "saved" });
      router.refresh();
    } catch (cause) {
      console.error("REVIEW_SAVE_UNCONFIRMED", cause);
      setState({ status: "error", message: "Save unconfirmed. Check the history or retry this same submission." });
    } finally {
      inFlight.current = false;
    }
  }

  return (
    <section className="review stack" aria-label="Editorial review">
      <div className="review-head">
        <label className="review-field">Review item
          <select className="input" value={item.rel} disabled={busy} onChange={(e) => {
            const next = data.items.find((candidate) => candidate.rel === e.target.value);
            if (next) choose(next);
          }}>
            {!current && <option value={item.rel}>Unavailable · {item.rel}</option>}
            {data.items.map((candidate) => <option key={candidate.rel} value={candidate.rel}>{candidate.rel || "Whole job"}</option>)}
          </select>
        </label>
        {cover && <div className="review-cover"><Badge tone="success">Selected thumbnail</Badge> <span className="mono">{cover.target}</span>
          {data.items.some((f) => f.rel === cover.target && f.revision === cover.revision) ? null : <Badge tone="warning">Earlier version</Badge>}
        </div>}
      </div>
      {data.warnings.map((w) => <p key={w} role="alert">{w}</p>)}
      {data.blocked && <p role="alert">{data.blocked}</p>}
      {stale && <div className="cmd-row" role="alert">
        <span>The file changed. Your draft still refers to the earlier version.</span>
        <button className="btn" type="button" onClick={() => {
          const next = current ?? data.items[0];
          if (next) choose(next);
        }}>Load current version</button>
      </div>}
      <div className="review-grid">
        <div className="review-preview">
          {item.kind === "job" && <p className="subtle">Leave direction for the entire job, even before the first render.</p>}
          {timed && <video ref={media} key={src} src={src} controls preload="metadata" aria-label={item.rel}
            className={item.kind === "audio" ? "review-audio" : "player"}
            onLoadedMetadata={() => setReady(true)} onError={() => setMediaError(true)} />}
          {item.kind === "image" && <img className="preview" key={src} src={src} alt={item.rel} onError={() => setMediaError(true)} />}
          {mediaError && <p role="alert">Preview unavailable. You can still leave a file note.</p>}
          {item.kind === "text" && <div className="review-script" aria-label="Select a paragraph">
            {item.paragraphs.map((text, index) => {
              const n = index + 1;
              return <button type="button" disabled={busy || stale} key={item.revision + "-" + n}
                aria-pressed={draft.paragraph === n} onClick={() => update({ paragraph: draft.paragraph === n ? null : n })}>
                <span className="mono">¶{n}</span><span>{text}</span>
              </button>;
            })}
          </div>}
          {timed && <div className="cmd-row">
            <button type="button" className="btn" disabled={busy || stale || !ready} onClick={anchor}>
              <Clock3 size={14} /> Mark current time
            </button>
            <span className="subtle">Writing a note pauses playback.</span>
          </div>}
        </div>
        <form className="stack" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
          <label className="review-field">Decision
            <select className="input" disabled={busy || stale || item.kind === "job"} value={draft.decision}
              onChange={(e) => {
                const decision = Object.keys(decisions).find((key): key is Draft["decision"] => key === e.target.value);
                if (decision) update({ decision });
              }}>
              {Object.entries(decisions).filter(([key]) => key !== "thumbnail" || item.kind === "image")
                .map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label className="review-field">Feedback
            <textarea className="input" rows={4} maxLength={2000} value={draft.note} disabled={busy}
              placeholder={draft.decision === "comment" ? "What should change?" : "Add a reason (optional)"}
              onFocus={() => { if (!wholeFile && !stale && !draft.note && draft.atMs === null) anchor(); }}
              onChange={(e) => update({ note: e.target.value })} />
          </label>
          {(draft.atMs !== null || draft.paragraph !== null) && <div className="cmd-row">
            <span className="mono">{draft.atMs !== null ? stamp(draft.atMs) : "Paragraph " + draft.paragraph}</span>
            <button type="button" className="btn" disabled={busy} onClick={() => {
              setWholeFile(true);
              update({ atMs: null, paragraph: null });
            }}>Whole file</button>
          </div>}
          <div className="cmd-row">
            <button className="btn review-save" disabled={busy || !!data.blocked || (stale && !pending.current) || (draft.decision === "comment" && !draft.note.trim())}>
              <MessageSquare size={14} />{busy ? "Saving…" : "Save feedback"}
            </button>
            {state.status === "saved" && <span role="status" className="review-saved"><Check size={15} /> Saved</span>}
            {dirty && !busy && <button className="btn" type="button" onClick={() => { setWholeFile(false); update(blank); }}><RotateCcw size={14} /> Reset</button>}
          </div>
          {state.status === "error" && <p role="alert">{state.message}</p>}
          <p className="subtle">Editorial only. Saving never approves an upload.</p>
        </form>
      </div>
      <section className="section">
        <h2 className="h-section">Feedback history <span className="subtle">{records.length}</span></h2>
        {data.total > records.length && <div className="cmd-row">
          <span className="subtle">Showing the latest {records.length} of {data.total} entries.</span>
          <button type="button" className="btn" disabled={busy} onClick={() => {
            const url = new URL(window.location.href);
            url.searchParams.set("history", String(records.length + 100));
            router.replace(url.pathname + url.search, { scroll: false });
          }}>Show earlier feedback</button>
        </div>}
        {!data.blocked && records.length === 0 && <p className="subtle">No feedback yet.</p>}
        <ol>
          {records.map((entry) => {
            const target = data.items.find((candidate) => candidate.rel === entry.target && candidate.revision === entry.revision);
            const same = entry.revision === item.revision && entry.target === item.rel;
            const key = decisionKey(entry);
            const superseded = key !== null && seen.has(key);
            if (key !== null) seen.add(key);
            return <li key={entry.id} className="review-entry">
              <div className="cmd-row">
                <Badge>{decisions[entry.decision]}</Badge>
                {superseded && <Badge>Superseded</Badge>}
                <span className="mono">{entry.target || "Whole job"}</span>
                {!target ? <Badge tone="warning">Earlier version</Badge> : !same ?
                  <button type="button" className="btn" disabled={busy} onClick={() => choose(target)}>Open item</button> : null}
                {entry.atMs !== null && (same && target ?
                  <button type="button" className="btn mono" disabled={!ready || busy} onClick={() => {
                    if (media.current && entry.atMs !== null) {
                      media.current.pause();
                      media.current.currentTime = entry.atMs / 1000;
                      media.current.focus();
                    }
                  }}>{stamp(entry.atMs)}</button> : <span className="mono">{stamp(entry.atMs)}</span>)}
                {entry.paragraph !== null && <span className="mono">¶{entry.paragraph}</span>}
                <time className="mono subtle" dateTime={entry.createdAt}>{entry.createdAt.slice(0, 19).replace("T", " ")} UTC</time>
              </div>
              {entry.note && <p>{entry.note}</p>}
            </li>;
          })}
        </ol>
      </section>
    </section>
  );
}
