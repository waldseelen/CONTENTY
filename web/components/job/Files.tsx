import Link from "next/link";
import { KeyValue } from "../KeyValue";
import { Markdown } from "../Markdown";
import { fmtBytes } from "@/lib/format";
import { isMediaName, type TreeNode } from "@/lib/filetree";
import { jobFileUrl } from "@/lib/paths";
import { isTextName, type TextFile } from "@/lib/textfile";

function fileHref(jobId: string, rel: string, view: string): string {
  return `/jobs/${encodeURIComponent(jobId)}?tab=files&file=${encodeURIComponent(rel)}&view=${view}`;
}

function Nodes({ nodes, jobId, open }: { nodes: TreeNode[]; jobId: string; open: string | null }): React.JSX.Element {
  return (
    <ul className="tree">
      {nodes.map((n) => (
        <li key={n.rel}>
          {n.kind === "dir" ? (
            <>
              <span className="tree-dir mono">{n.name}/</span>
              {n.children.length > 0 ? <Nodes nodes={n.children} jobId={jobId} open={open} /> : <span className="subtle">{n.truncated ? " (deeper levels not shown)" : " (empty)"}</span>}
            </>
          ) : (
            <span className="tree-file">
              {isTextName(n.name) ? (
                <Link href={fileHref(jobId, n.rel, "preview")} className="mono" aria-current={open === n.rel ? "true" : undefined} scroll={false}>{n.name}</Link>
              ) : isMediaName(n.name) ? (
                <a href={jobFileUrl(jobId, n.rel)} className="mono">{n.name}</a>
              ) : (
                <span className="mono">{n.name}</span>
              )}
              <span className="subtle mono">{fmtBytes(n.bytes)}</span>
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function parsedJson(text: string): { ok: true; value: unknown } | { ok: false } {
  try {
    return { ok: true, value: JSON.parse(text) };
  } catch {
    return { ok: false };
  }
}

function Reader({ file, jobId, raw }: { file: TextFile; jobId: string; raw: boolean }): React.JSX.Element {
  if (file.status === "missing") return <p className="subtle">{file.rel} no longer exists.</p>;
  if (file.status === "refused") return <p className="subtle">{file.rel} cannot be opened: {file.reason}</p>;
  const json = file.kind === "json" ? parsedJson(file.text) : null;
  const canPreview = file.kind === "markdown" || (json !== null && json.ok);
  const showRaw = raw || !canPreview;
  return (
    <article className="reader">
      <header className="reader-head">
        <span className="mono">{file.rel}</span>
        {canPreview ? (
          <span className="chips">
            <Link href={fileHref(jobId, file.rel, "preview")} className="chip" aria-current={showRaw ? undefined : "true"} scroll={false}>Preview</Link>
            <Link href={fileHref(jobId, file.rel, "raw")} className="chip" aria-current={showRaw ? "true" : undefined} scroll={false}>Raw</Link>
          </span>
        ) : null}
      </header>
      {showRaw ? <pre className="pre pre-wrap">{file.text}</pre> : json !== null && json.ok ? <KeyValue value={json.value} /> : <Markdown source={file.text} />}
    </article>
  );
}

export function Files({ tree, jobId, file, raw }: { tree: TreeNode[]; jobId: string; file: TextFile | null; raw: boolean }): React.JSX.Element {
  return (
    <section className="section files-split">
      <div>
        <h2 className="h-section">Job folder</h2>
        {tree.length === 0 ? <p className="subtle">The folder is empty.</p> : <Nodes nodes={tree} jobId={jobId} open={file?.rel ?? null} />}
      </div>
      <div className="reader-pane">
        {file === null ? <p className="subtle">Pick a text file to read it here.</p> : <Reader file={file} jobId={jobId} raw={raw} />}
      </div>
    </section>
  );
}
