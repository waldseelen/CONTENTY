import { isRecord } from "@/lib/parse";

const MAX_DEPTH = 4;
const MAX_ITEMS = 24;
const MAX_TEXT = 240;

function Scalar({ v }: { v: unknown }): React.JSX.Element {
  if (v === null) return <span className="subtle">null</span>;
  if (typeof v === "string") return <span className="kv-text">{v.length > MAX_TEXT ? `${v.slice(0, MAX_TEXT)}...` : v}</span>;
  if (typeof v === "number" || typeof v === "boolean") return <span className="mono">{String(v)}</span>;
  return <span className="subtle">?</span>;
}

/** Compact key/value rendering of any parsed JSON value. Depth and length are capped. */
export function KeyValue({ value, depth = 0 }: { value: unknown; depth?: number }): React.JSX.Element {
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="subtle">empty list</span>;
    if (depth >= MAX_DEPTH) return <span className="subtle">{`${value.length} items`}</span>;
    const shown = value.slice(0, MAX_ITEMS);
    return (
      <ol className="kv-list">
        {shown.map((item, i) => <li key={i}><KeyValue value={item} depth={depth + 1} /></li>)}
        {value.length > shown.length ? <li className="subtle">{`+${value.length - shown.length} more`}</li> : null}
      </ol>
    );
  }
  if (isRecord(value)) {
    const entries = Object.entries(value);
    if (entries.length === 0) return <span className="subtle">empty</span>;
    if (depth >= MAX_DEPTH) return <span className="subtle">{`${entries.length} keys`}</span>;
    return (
      <dl className="kv">
        {entries.slice(0, MAX_ITEMS * 2).map(([k, v]) => (
          <div key={k} className="kv-row">
            <dt>{k}</dt>
            <dd><KeyValue value={v} depth={depth + 1} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <Scalar v={value} />;
}
