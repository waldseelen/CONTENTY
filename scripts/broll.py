#!/usr/bin/env python3
"""broll.py — Modular Pexels/Pixabay B-roll fetcher with MD5 atomic cache & sources.json logging.

Usage:
  python scripts/broll.py --query "server room" --orientation portrait --count 2 --out 03-graphics/broll --sources 06-metadata/sources.json --json
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _probe_video(ffprobe_bin: str, path: Path) -> dict | None:
    res = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        return None
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return None
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vs:
        return None
    dur = float(data.get("format", {}).get("duration") or vs.get("duration") or 0.0)
    if dur <= 0:
        return None
    return {"width": int(vs.get("width") or 0), "height": int(vs.get("height") or 0), "duration": round(dur, 2)}


def _default_cache_dir() -> Path:
    env_jobs = os.environ.get("STUDIO_JOBS")
    base = Path(env_jobs) if env_jobs else (REPO_ROOT / "workspace")
    return base / "_cache" / "broll"


def _load_sources(path: Path | None) -> dict:
    if path and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("sources"), list):
                return data
        except json.JSONDecodeError:
            pass
    return {"project": path.parent.parent.name if path else "unknown", "sources": []}


def _save_sources_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _pick_rendition(files: list[dict], orientation: str) -> dict | None:
    min_w, min_h = (720, 1080) if orientation == "portrait" else (1280, 720)
    valid = []
    for vf in files:
        w, h = int(vf.get("width") or 0), int(vf.get("height") or 0)
        link = vf.get("link") or vf.get("url")
        if not link or w <= 0 or h <= 0:
            continue
        orient_ok = (h >= w) if orientation == "portrait" else (w >= h)
        if orient_ok and w >= min_w and h >= min_h:
            valid.append((w * h, {"url": link, "width": w, "height": h}))
    if not valid:
        return None
    valid.sort(key=lambda item: item[0])
    return valid[0][1]


def _search_pexels(query: str, orientation: str, min_dur: float, count: int, api_key: str) -> list[dict]:
    qs = urllib.parse.urlencode({"query": query, "orientation": orientation, "per_page": max(10, count * 4)})
    req = urllib.request.Request(
        f"https://api.pexels.com/videos/search?{qs}",
        headers={"Authorization": api_key, "User-Agent": "contenty-broll/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out: list[dict] = []
    for v in data.get("videos", []):
        dur = float(v.get("duration") or 0)
        if dur < min_dur:
            continue
        best = _pick_rendition(v.get("video_files", []), orientation)
        if not best:
            continue
        out.append({
            "id": str(v.get("id")),
            "provider": "pexels",
            "url": best["url"],
            "page_url": v.get("url") or best["url"],
            "author": (v.get("user") or {}).get("name") or "Pexels Creator",
            "license": "Pexels License (Free, No Attribution Required)",
            "width": best["width"],
            "height": best["height"],
            "duration": dur,
        })
    return out


def _search_pixabay(query: str, orientation: str, min_dur: float, count: int, api_key: str) -> list[dict]:
    qs = urllib.parse.urlencode({"key": api_key, "q": query, "per_page": max(10, count * 4)})
    req = urllib.request.Request(
        f"https://pixabay.com/api/videos/?{qs}",
        headers={"User-Agent": "contenty-broll/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out: list[dict] = []
    for hit in data.get("hits", []):
        dur = float(hit.get("duration") or 0)
        if dur < min_dur:
            continue
        vids = hit.get("videos") or {}
        files = [{"url": info.get("url"), "width": info.get("width"), "height": info.get("height")} for info in vids.values() if isinstance(info, dict)]
        best = _pick_rendition(files, orientation)
        if not best:
            continue
        out.append({
            "id": str(hit.get("id")),
            "provider": "pixabay",
            "url": best["url"],
            "page_url": hit.get("pageURL") or best["url"],
            "author": hit.get("user") or "Pixabay Creator",
            "license": "Pixabay Content License (Free Commercial)",
            "width": best["width"],
            "height": best["height"],
            "duration": dur,
        })
    return out


def _load_manifest_candidates(path: Path, orientation: str, min_dur: float) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    items = raw.get("results", raw) if isinstance(raw, dict) else raw
    def_w, def_h = (1080, 1920) if orientation == "portrait" else (1920, 1080)
    min_w, min_h = (720, 1080) if orientation == "portrait" else (1280, 720)
    out: list[dict] = []
    for item in items:
        dur = float(item["duration"]) if item.get("duration") is not None else min_dur
        w = int(item["width"]) if item.get("width") is not None else def_w
        h = int(item["height"]) if item.get("height") is not None else def_h
        orient_ok = (h >= w) if orientation == "portrait" else (w >= h)
        if dur >= min_dur and orient_ok and w >= min_w and h >= min_h and item.get("url"):
            out.append({
                "id": str(item.get("id") or hashlib.md5(str(item["url"]).encode()).hexdigest()[:10]),
                "provider": str(item.get("provider") or "local-manifest"),
                "url": str(item["url"]),
                "page_url": str(item.get("page_url") or item["url"]),
                "author": str(item.get("author") or "Unknown"),
                "license": str(item.get("license") or "Verified Local"),
                "width": w,
                "height": h,
                "duration": dur,
            })
    return out


def _resolve_local_path(url: str) -> Path | None:
    if url.startswith("file://"):
        parsed = urllib.parse.urlparse(url)
        return Path(urllib.request.url2pathname(parsed.path))
    if not url.startswith(("http://", "https://")):
        return Path(url)
    return None


def _fetch_to_cache(url: str, cache_dir: Path, ffprobe_bin: str) -> tuple[Path, bool]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(url.encode("utf-8")).hexdigest()
    cached = cache_dir / f"vid-{digest}.mp4"
    if cached.is_file() and _probe_video(ffprobe_bin, cached):
        return cached, True

    tmp = cache_dir / f".vid-{digest}-tmp.mp4"
    try:
        local_cand = _resolve_local_path(url)
        if local_cand is not None:
            if not local_cand.is_file():
                raise RuntimeError(f"Yerel B-roll dosyasi bulunamadi: {local_cand}")
            shutil.copy2(local_cand, tmp)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "contenty-broll/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:
                shutil.copyfileobj(resp, fh)
        if not _probe_video(ffprobe_bin, tmp):
            raise RuntimeError(f"Indirilen B-roll ffprobe dogrulamasindan gecemedi: {url}")
        os.replace(tmp, cached)
    finally:
        if tmp.exists():
            tmp.unlink()
    return cached, False


def _normalize_clip(ffmpeg_bin: str, src: Path, dst: Path, size_str: str) -> None:
    m = re.fullmatch(r"(\d+)x(\d+)", size_str)
    if not m:
        raise RuntimeError(f"Gecersiz --normalize boyutu: {size_str} (ornek: 1080x1920)")
    w, h = int(m.group(1)), int(m.group(2))
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=30"
    res = subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-i", str(src), "-vf", vf, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(dst)],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "FFmpeg B-roll normalize failed")


def main() -> int:
    parser = argparse.ArgumentParser(description="Modular B-roll fetcher with MD5 atomic cache & attribution log")
    parser.add_argument("--query", required=True, help="English stock search keywords")
    parser.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait")
    parser.add_argument("--count", type=int, default=2, help="Number of clips to fetch")
    parser.add_argument("--min-duration", type=float, default=4.0, help="Minimum clip duration (s)")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for selected clips")
    parser.add_argument("--provider", choices=["auto", "pexels", "pixabay"], default="auto")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Shared MD5 B-roll cache directory")
    parser.add_argument("--sources", type=Path, default=None, help="Path to 06-metadata/sources.json")
    parser.add_argument("--from-manifest", type=Path, default=None, help="Offline local search JSON fixture")
    parser.add_argument("--normalize", default=None, help="Optional WxH normalization via FFmpeg (e.g. 1080x1920)")
    parser.add_argument("--dry-run", action="store_true", help="Select clips without downloading/copying files")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    args = parser.parse_args()

    ffprobe_bin = shutil.which("ffprobe")
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffprobe_bin or (args.normalize and not ffmpeg_bin):
        print("HATA: ffprobe (ve --normalize icin ffmpeg) gerekli.", file=sys.stderr)
        return 2

    sources_data = _load_sources(args.sources)
    used_keys = {(str(s.get("provider")), str(s.get("id"))) for s in sources_data["sources"]}

    candidates: list[dict] = []
    if args.from_manifest:
        candidates = _load_manifest_candidates(args.from_manifest, args.orientation, args.min_duration)
    else:
        pexels_key = os.environ.get("PEXELS_API_KEY", "")
        pixabay_key = os.environ.get("PIXABAY_API_KEY", "")
        if args.provider in ("auto", "pexels") and pexels_key:
            candidates.extend(_search_pexels(args.query, args.orientation, args.min_duration, args.count, pexels_key))
        unused_count = sum(1 for c in candidates if (c["provider"], c["id"]) not in used_keys)
        if unused_count < args.count and args.provider in ("auto", "pixabay") and pixabay_key:
            candidates.extend(_search_pixabay(args.query, args.orientation, args.min_duration, args.count, pixabay_key))
        if not candidates and not pexels_key and not pixabay_key:
            print("HATA: PEXELS_API_KEY / PIXABAY_API_KEY tanimli degil (veya --from-manifest kullan).", file=sys.stderr)
            return 2

    target_count = max(0, args.count)
    selected: list[dict] = []
    seen_batch: set[tuple[str, str]] = set()
    for c in candidates:
        key = (c["provider"], c["id"])
        if key in used_keys or key in seen_batch:
            continue
        seen_batch.add(key)
        selected.append(c)
        if len(selected) >= target_count:
            break

    cache_dir = args.cache_dir or _default_cache_dir()
    if not args.dry_run:
        args.out.mkdir(parents=True, exist_ok=True)
    slug_q = re.sub(r"[^a-zA-Z0-9_-]+", "_", args.query.strip().lower()).strip("_") or "broll"

    staged: list[dict] = []
    try:
        for idx, item in enumerate(selected, start=1):
            out_file = args.out / f"{slug_q}_{idx:02d}_{item['id']}.mp4"
            if args.dry_run:
                staged.append({**item, "local_file": str(out_file), "cache_hit": False, "dry_run": True})
                continue
            cached_path, cache_hit = _fetch_to_cache(item["url"], cache_dir, ffprobe_bin)
            if args.normalize and ffmpeg_bin:
                _normalize_clip(ffmpeg_bin, cached_path, out_file, args.normalize)
            else:
                shutil.copy2(cached_path, out_file)
            entry = {
                "id": item["id"],
                "provider": item["provider"],
                "query": args.query,
                "url": item["page_url"],
                "download_url": item["url"],
                "author": item["author"],
                "license": item["license"],
                "cached_file": str(cached_path),
                "local_file": str(out_file),
                "cache_hit": cache_hit,
                "added_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            }
            staged.append(entry)
            sources_data["sources"].append(entry)
            used_keys.add((item["provider"], item["id"]))
    except RuntimeError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2

    if args.sources and not args.dry_run:
        _save_sources_atomic(args.sources, sources_data)

    payload = {"query": args.query, "count": len(staged), "cache_dir": str(cache_dir), "clips": staged}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"B-roll hazir ({len(staged)} klip): {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
