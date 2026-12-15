// Tiny markdown parser -> typed blocks. Rendering builds React elements from these, never an HTML string.
export type Inline =
  | { t: "text"; v: string }
  | { t: "code"; v: string }
  | { t: "strong"; v: Inline[] }
  | { t: "em"; v: Inline[] }
  | { t: "link"; href: string; v: Inline[] };

export type Block =
  | { t: "h"; level: number; v: Inline[] }
  | { t: "p"; v: Inline[] }
  | { t: "ul" | "ol"; items: Inline[][] }
  | { t: "code"; v: string }
  | { t: "quote"; v: Inline[] }
  | { t: "hr" }
  | { t: "table"; head: Inline[][]; rows: Inline[][][] };

const INLINE = /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*|\[([^\]]+)\]\(([^)\s]+)\)/;

export function parseInline(src: string): Inline[] {
  const out: Inline[] = [];
  let rest = src;
  while (rest.length > 0) {
    const m = INLINE.exec(rest);
    if (!m) {
      out.push({ t: "text", v: rest });
      break;
    }
    if (m.index > 0) out.push({ t: "text", v: rest.slice(0, m.index) });
    if (m[1] !== undefined) out.push({ t: "code", v: m[1] });
    else if (m[2] !== undefined) out.push({ t: "strong", v: parseInline(m[2]) });
    else if (m[3] !== undefined) out.push({ t: "em", v: parseInline(m[3]) });
    else if (m[4] !== undefined && m[5] !== undefined) {
      if (/^https?:\/\//i.test(m[5])) out.push({ t: "link", href: m[5], v: parseInline(m[4]) });
      else out.push({ t: "text", v: m[4] });
    }
    rest = rest.slice(m.index + m[0].length);
  }
  return out;
}

function splitRow(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

const isTableSep = (line: string): boolean => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").replace(/<!--[\s\S]*?-->/g, "").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  const startsBlock = (l: string): boolean => /^(#{1,6}\s|```|>\s?|[-*]\s|\d+\.\s|---+\s*$)/.test(l) || l.trim() === "";
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (line.trim() === "") {
      i += 1;
      continue;
    }
    if (line.startsWith("```")) {
      const buf: string[] = [];
      i += 1;
      while (i < lines.length && !(lines[i] ?? "").startsWith("```")) {
        buf.push(lines[i] ?? "");
        i += 1;
      }
      i += 1;
      blocks.push({ t: "code", v: buf.join("\n") });
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h && h[1] !== undefined && h[2] !== undefined) {
      blocks.push({ t: "h", level: h[1].length, v: parseInline(h[2]) });
      i += 1;
      continue;
    }
    if (/^---+\s*$/.test(line)) {
      blocks.push({ t: "hr" });
      i += 1;
      continue;
    }
    if (line.includes("|") && isTableSep(lines[i + 1] ?? "")) {
      const head = splitRow(line).map(parseInline);
      const rows: Inline[][][] = [];
      i += 2;
      while (i < lines.length && (lines[i] ?? "").includes("|") && (lines[i] ?? "").trim() !== "") {
        rows.push(splitRow(lines[i] ?? "").map(parseInline));
        i += 1;
      }
      blocks.push({ t: "table", head, rows });
      continue;
    }
    const listKind = /^[-*]\s/.test(line) ? "ul" : /^\d+\.\s/.test(line) ? "ol" : null;
    if (listKind) {
      const items: Inline[][] = [];
      const marker = listKind === "ul" ? /^[-*]\s+/ : /^\d+\.\s+/;
      while (i < lines.length && marker.test(lines[i] ?? "")) {
        items.push(parseInline((lines[i] ?? "").replace(marker, "")));
        i += 1;
      }
      blocks.push({ t: listKind, items });
      continue;
    }
    if (line.startsWith(">")) {
      const buf: string[] = [];
      while (i < lines.length && (lines[i] ?? "").startsWith(">")) {
        buf.push((lines[i] ?? "").replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push({ t: "quote", v: parseInline(buf.join(" ")) });
      continue;
    }
    const buf: string[] = [line.trim()];
    i += 1;
    while (i < lines.length && !startsBlock(lines[i] ?? "")) {
      buf.push((lines[i] ?? "").trim());
      i += 1;
    }
    blocks.push({ t: "p", v: parseInline(buf.join(" ")) });
  }
  return blocks;
}
