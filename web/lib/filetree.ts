// Depth-limited read-only listing of a job folder. Names and sizes only.
import fs from "node:fs";
import path from "node:path";

export type TreeNode = { name: string; rel: string; kind: "dir" | "file"; bytes: number | null; children: TreeNode[]; truncated: boolean };

const MAX_DEPTH = 3;
const MAX_PER_DIR = 60;

export function listTree(absDir: string, rel = "", depth = 0): TreeNode[] {
  let entries: fs.Dirent[];
  try {
    entries = fs.readdirSync(absDir, { withFileTypes: true });
  } catch {
    return [];
  }
  entries.sort((a, b) => Number(b.isDirectory()) - Number(a.isDirectory()) || a.name.localeCompare(b.name));
  const nodes: TreeNode[] = [];
  for (const e of entries.slice(0, MAX_PER_DIR)) {
    if (e.name.toLowerCase() === ".secrets") continue;
    const childRel = rel === "" ? e.name : `${rel}/${e.name}`;
    const abs = path.join(absDir, e.name);
    if (e.isDirectory()) {
      const deeper = depth + 1 < MAX_DEPTH;
      nodes.push({ name: e.name, rel: childRel, kind: "dir", bytes: null, children: deeper ? listTree(abs, childRel, depth + 1) : [], truncated: !deeper });
    } else if (e.isFile()) {
      let bytes: number | null = null;
      try {
        bytes = fs.statSync(abs).size;
      } catch {
        bytes = null;
      }
      nodes.push({ name: e.name, rel: childRel, kind: "file", bytes, children: [], truncated: false });
    }
  }
  return nodes;
}

export function listFilesFlat(absDir: string, rel: string): { rel: string; bytes: number | null }[] {
  const out: { rel: string; bytes: number | null }[] = [];
  const walk = (nodes: TreeNode[]): void => {
    for (const n of nodes) {
      if (n.kind === "file") out.push({ rel: n.rel, bytes: n.bytes });
      else walk(n.children);
    }
  };
  walk(listTree(absDir, rel, 1));
  return out;
}

const MEDIA = new Set([".mp4", ".webm", ".mov", ".mkv", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp3", ".wav", ".m4a", ".ogg"]);
export function isMediaName(name: string): boolean {
  return MEDIA.has(path.extname(name).toLowerCase());
}
export function mediaKind(name: string): "video" | "image" | "audio" | null {
  const e = path.extname(name).toLowerCase();
  if ([".mp4", ".webm", ".mov", ".mkv"].includes(e)) return "video";
  if ([".png", ".jpg", ".jpeg", ".webp", ".gif"].includes(e)) return "image";
  if ([".mp3", ".wav", ".m4a", ".ogg"].includes(e)) return "audio";
  return null;
}
