import { parseMarkdown, type Block, type Inline } from "@/lib/markdown";

function Inlines({ items }: { items: Inline[] }): React.JSX.Element {
  return (
    <>
      {items.map((n, i) => {
        // Inline nodes have no identity; position within one fixed parse is stable.
        switch (n.t) {
          case "text":
            return <span key={i}>{n.v}</span>;
          case "code":
            return <code key={i}>{n.v}</code>;
          case "strong":
            return <strong key={i}><Inlines items={n.v} /></strong>;
          case "em":
            return <em key={i}><Inlines items={n.v} /></em>;
          case "link":
            return <a key={i} href={n.href} target="_blank" rel="noopener noreferrer"><Inlines items={n.v} /></a>;
        }
      })}
    </>
  );
}

function BlockView({ block }: { block: Block }): React.JSX.Element {
  switch (block.t) {
    case "h":
      return block.level <= 2 ? <h3><Inlines items={block.v} /></h3> : <h4><Inlines items={block.v} /></h4>;
    case "p":
      return <p><Inlines items={block.v} /></p>;
    case "ul":
      return <ul>{block.items.map((it, i) => <li key={i}><Inlines items={it} /></li>)}</ul>;
    case "ol":
      return <ol>{block.items.map((it, i) => <li key={i}><Inlines items={it} /></li>)}</ol>;
    case "code":
      return <pre className="pre"><code>{block.v}</code></pre>;
    case "quote":
      return <blockquote><Inlines items={block.v} /></blockquote>;
    case "hr":
      return <hr />;
    case "table":
      return (
        <div className="table-wrap">
          <table className="table">
            <thead><tr>{block.head.map((c, i) => <th key={i}><Inlines items={c} /></th>)}</tr></thead>
            <tbody>{block.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}><Inlines items={c} /></td>)}</tr>)}</tbody>
          </table>
        </div>
      );
  }
}

export function Markdown({ source }: { source: string }): React.JSX.Element {
  const blocks = parseMarkdown(source);
  return (
    <div className="prose">
      {blocks.map((b, i) => <BlockView key={i} block={b} />)}
    </div>
  );
}
