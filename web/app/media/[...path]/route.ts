// The one media route: streams files inside the studio root, honours Range, never serves .secrets.
import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import { resolveInsideReal, studioRoot } from "@/lib/paths";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const TYPES = new Map<string, string>([
  [".mp4", "video/mp4"], [".m4v", "video/mp4"], [".webm", "video/webm"], [".mov", "video/quicktime"], [".mkv", "video/x-matroska"],
  [".png", "image/png"], [".jpg", "image/jpeg"], [".jpeg", "image/jpeg"], [".webp", "image/webp"], [".gif", "image/gif"],
  [".mp3", "audio/mpeg"], [".wav", "audio/wav"], [".m4a", "audio/mp4"], [".ogg", "audio/ogg"],
  [".json", "text/plain; charset=utf-8"], [".md", "text/plain; charset=utf-8"], [".txt", "text/plain; charset=utf-8"], [".srt", "text/plain; charset=utf-8"], [".vtt", "text/plain; charset=utf-8"],
]);

const BASE_HEADERS = {
  "Accept-Ranges": "bytes",
  "X-Content-Type-Options": "nosniff",
  "Content-Security-Policy": "default-src 'none'; sandbox",
  "Cache-Control": "no-store",
};

function deny(status: number, code: string): Response {
  return new Response(code, { status, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" } });
}

type Range = { start: number; end: number } | "unsatisfiable" | null;

function parseRange(header: string | null, size: number): Range {
  if (!header) return null;
  const m = /^bytes=(\d*)-(\d*)$/.exec(header.trim());
  if (!m) return null;
  const [, a = "", b = ""] = m;
  if (a === "" && b === "") return null;
  let start: number;
  let end: number;
  if (a === "") {
    const suffix = Number(b);
    if (suffix === 0) return "unsatisfiable";
    start = Math.max(0, size - suffix);
    end = size - 1;
  } else {
    start = Number(a);
    end = b === "" ? size - 1 : Math.min(Number(b), size - 1);
  }
  if (start >= size || start > end) return "unsatisfiable";
  return { start, end };
}

export async function GET(request: Request, ctx: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const { path: segments } = await ctx.params;
  const rel = segments.join("/");
  const safe = await resolveInsideReal(studioRoot(), rel);
  if (!safe.ok) return deny(safe.code === "PATH_FORBIDDEN" ? 403 : 400, safe.code);
  let stat: fs.Stats;
  try {
    stat = await fs.promises.stat(safe.abs);
  } catch {
    return deny(404, "NOT_FOUND");
  }
  if (!stat.isFile()) return deny(404, "NOT_FOUND");
  const type = TYPES.get(path.extname(safe.abs).toLowerCase()) ?? "application/octet-stream";
  const range = parseRange(request.headers.get("range"), stat.size);
  if (range === "unsatisfiable") {
    return new Response(null, { status: 416, headers: { ...BASE_HEADERS, "Content-Range": `bytes */${stat.size}` } });
  }
  const start = range ? range.start : 0;
  const end = range ? range.end : stat.size - 1;
  const length = stat.size === 0 ? 0 : end - start + 1;
  const headers: Record<string, string> = { ...BASE_HEADERS, "Content-Type": type, "Content-Length": String(length) };
  if (range) headers["Content-Range"] = `bytes ${start}-${end}/${stat.size}`;
  if (request.method === "HEAD" || length === 0) return new Response(null, { status: range ? 206 : 200, headers });
  const stream = fs.createReadStream(safe.abs, { start, end });
  const body = Readable.toWeb(stream);
  // Readable.toWeb yields a node:stream/web ReadableStream; Response accepts it at runtime.
  return new Response(body as unknown as ReadableStream, { status: range ? 206 : 200, headers });
}

export { GET as HEAD };
