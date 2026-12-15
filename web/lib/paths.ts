// Path safety lives here and only here. Every file the viewer touches is resolved through resolveInside.
import fs from "node:fs";
import path from "node:path";

export function repoRoot(): string {
  return path.resolve(process.cwd(), "..");
}

export function studioRoot(): string {
  const fromEnv = process.env["CONTENTY_STUDIO"];
  if (fromEnv && fromEnv.trim() !== "") return path.resolve(fromEnv);
  const parent = path.resolve(repoRoot(), "..");
  if (fs.existsSync(path.join(parent, ".contenty-studio"))) return parent;
  return path.join(repoRoot(), "studio");
}

export function factoryTemplatesDir(): string {
  return path.join(repoRoot(), "templates", "factory");
}

export type SafePath =
  | { ok: true; abs: string; rel: string }
  | { ok: false; code: "PATH_INVALID" | "PATH_FORBIDDEN" | "PATH_ESCAPE" };

const SECRET_DIR = ".secrets";

/** Resolve `rel` (forward slashes) under `root`. Rejects `..`, absolute paths, drive letters, backslashes, NUL, `.secrets`. */
export function resolveInside(root: string, rel: string): SafePath {
  if (rel.includes("\0") || rel.includes("\\") || rel.startsWith("/") || /^[a-zA-Z]:/.test(rel)) {
    return { ok: false, code: "PATH_INVALID" };
  }
  const segments: string[] = [];
  for (const seg of rel.split("/")) {
    if (seg === "" || seg === ".") continue;
    if (seg === ".." || seg.includes(":")) return { ok: false, code: "PATH_INVALID" };
    if (seg.toLowerCase() === SECRET_DIR) return { ok: false, code: "PATH_FORBIDDEN" };
    segments.push(seg);
  }
  const abs = path.resolve(root, ...segments);
  const back = path.relative(root, abs);
  if (back.startsWith("..") || path.isAbsolute(back)) return { ok: false, code: "PATH_ESCAPE" };
  return { ok: true, abs, rel: segments.join("/") };
}

/** Same as resolveInside, then follows symlinks and asserts the real file is still inside the real root. */
export async function resolveInsideReal(root: string, rel: string): Promise<SafePath> {
  const first = resolveInside(root, rel);
  if (!first.ok) return first;
  try {
    const [realRoot, realFile] = await Promise.all([fs.promises.realpath(/* turbopackIgnore: true */ root), fs.promises.realpath(/* turbopackIgnore: true */ first.abs)]);
    const back = path.relative(realRoot, realFile);
    if (back.startsWith("..") || path.isAbsolute(back)) return { ok: false, code: "PATH_ESCAPE" };
    const secret = back.split(path.sep).some((s) => s.toLowerCase() === SECRET_DIR);
    if (secret) return { ok: false, code: "PATH_FORBIDDEN" };
    return { ok: true, abs: realFile, rel: first.rel };
  } catch {
    return first;
  }
}

export function mediaUrl(rel: string): string {
  return "/media/" + rel.split("/").map(encodeURIComponent).join("/");
}

export function jobFileUrl(jobId: string, rel: string): string {
  return mediaUrl(`jobs/${jobId}/${rel}`);
}
