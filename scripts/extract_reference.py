#!/usr/bin/env python3
"""extract_reference.py — Reverse-engineer a reference video into keyframes, cut cadence, and REFERANS.md notes.

Usage:
  python scripts/extract_reference.py <video_file_or_url> --outdir <work_dir> [--interval 10] [--max-frames 8] [--transcribe] [--json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        print(f"HATA: {name} bulunamadi.", file=sys.stderr)
        sys.exit(2)
    return p


def _slugify(val: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", val.strip()).strip("-").lower()
    return s or "reference-video"


def _download_url(url: str, dest_dir: Path) -> Path:
    yt_dlp = _require_bin("yt-dlp")
    dest_dir.mkdir(parents=True, exist_ok=True)
    for old in dest_dir.glob("source.*"):
        if old.is_file():
            old.unlink()
    out_tpl = str(dest_dir / "source.%(ext)s")
    res = subprocess.run(
        [
            yt_dlp, "--no-playlist", "--write-info-json",
            "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
            "--merge-output-format", "mp4",
            "--print", "after_move:filepath",
            "-o", out_tpl, url,
        ],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "yt-dlp indirimi basarisiz")
    lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    if lines and Path(lines[-1]).is_file():
        return Path(lines[-1])
    vids = [p for p in sorted(dest_dir.glob("source.*")) if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not vids:
        raise RuntimeError("Indirilen video dosyasi bulunamadi.")
    return vids[0]


def _probe_meta(ffprobe_bin: str, video: Path) -> dict:
    res = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "ffprobe failed")
    data = json.loads(res.stdout)
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vs:
        raise RuntimeError("Video akisi bulunamadi")
    dur = float(data.get("format", {}).get("duration") or vs.get("duration") or 0.0)
    if dur <= 0:
        raise RuntimeError(f"Gecersiz video suresi: {dur}s")
    return {"duration_s": round(dur, 2), "width": int(vs.get("width") or 0), "height": int(vs.get("height") or 0)}


def _detect_scene_cuts(ffmpeg_bin: str, video: Path) -> list[float]:
    res = subprocess.run(
        [ffmpeg_bin, "-v", "info", "-i", str(video), "-vf", "select='gt(scene,0.3)',showinfo", "-fps_mode", "vfr", "-f", "null", os.devnull],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr[-400:].strip() or "Sahne analizi basarisiz")
    cuts: list[float] = []
    for line in res.stderr.splitlines():
        if "pts_time:" in line:
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                cuts.append(round(float(m.group(1)), 2))
    return cuts


def _extract_strip_and_frames(
    ffmpeg_bin: str, video: Path, ref_dir: Path, frames_dir: Path, duration_s: float, cuts: list[float], interval: int, max_frames: int
) -> tuple[Path, list[tuple[float, Path]]]:
    ref_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)
    strip_path = ref_dir / "serit.jpg"
    step = max(1, min(interval, max(1, int(duration_s / 4)))) if duration_s > 0 else interval
    res_strip = subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-i", str(video), "-vf", f"fps=1/{step},scale=320:-2,tile=5x4", "-frames:v", "1", str(strip_path)],
        capture_output=True, text=True, check=False,
    )
    if res_strip.returncode != 0 or not strip_path.is_file():
        raise RuntimeError(res_strip.stderr.strip() or "Serit uretimi basarisiz")

    sample_times: list[float] = [0.0]
    for c in cuts:
        if all(abs(c - prev) >= 1.0 for prev in sample_times) and len(sample_times) < max_frames:
            sample_times.append(c)
    if len(sample_times) < max_frames and duration_s > 1.0:
        slots = max_frames - len(sample_times)
        for i in range(1, slots + 1):
            t = round((duration_s * i) / (slots + 1), 2)
            if all(abs(t - prev) >= 0.8 for prev in sample_times):
                sample_times.append(t)
    sample_times = sorted(sample_times)[:max_frames]

    extracted: list[tuple[float, Path]] = []
    for idx, ts in enumerate(sample_times, start=1):
        out_jpg = frames_dir / f"kare_{idx:02d}.jpg"
        res_f = subprocess.run(
            [ffmpeg_bin, "-y", "-v", "error", "-ss", str(ts), "-i", str(video), "-frames:v", "1", "-vf", "scale=640:-2", str(out_jpg)],
            capture_output=True, text=True, check=False,
        )
        if res_f.returncode == 0 and out_jpg.is_file():
            extracted.append((ts, out_jpg))
    return strip_path, extracted


def _fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


def _write_note(
    note_path: Path, slug: str, source: str, meta: dict, cuts: list[float], strip_path: Path, frames: list[tuple[float, Path]]
) -> None:
    dur_min = max(meta["duration_s"] / 60.0, 1e-6)
    cuts_per_min = round(len(cuts) / dur_min, 1)
    lines = [
        f"# Referans Analizi — {slug}",
        "",
        f"- **Kaynak:** `{source}`",
        f"- **Ölçüm:** {meta['width']}x{meta['height']} · {meta['duration_s']} sn · {len(cuts)} kesim (~{cuts_per_min} kesim/dk)",
        f"- **Genel Şerit:** `serit.jpg`",
        "",
        "## Mekanizma Tablosu (`REFERANS.md` Formatı)",
        "| Zaman | Ne oluyor | Neden çalışıyor | Bizde nasıl |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for ts, jpg in frames:
        lines.append(f"| {_fmt_mmss(ts)} (`../referans-kareleri/{slug}/{jpg.name}`) | <!-- Karedeki görsel/tempo/yazı --> | <!-- İzleyici etkisi --> | <!-- Marka kilidimize uyarlama --> |")
    lines.extend(["", "## Kesim Zamanları (sn)", ", ".join(str(c) for c in cuts) if cuts else "(tek kesintisiz plan)"])
    note_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract keyframes, scene cuts, and REFERANS.md note from a video")
    parser.add_argument("source", help="Local video path or URL (http/https)")
    parser.add_argument("--outdir", type=Path, required=True, help="Output base directory")
    parser.add_argument("--slug", default=None, help="Reference folder slug")
    parser.add_argument("--interval", type=int, default=10, help="Contact strip interval seconds (default: 10)")
    parser.add_argument("--max-frames", type=int, default=8, help="Max keyframes to extract (default: 8)")
    parser.add_argument("--transcribe", action="store_true", help="Also run scripts/transcribe.py if available")
    parser.add_argument("--lang", default="tr", help="Transcript language (default: tr)")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    args = parser.parse_args()

    ffmpeg_bin = _require_bin("ffmpeg")
    ffprobe_bin = _require_bin("ffprobe")

    is_url = args.source.startswith(("http://", "https://"))
    default_slug = f"ref-{hashlib.md5(args.source.encode('utf-8')).hexdigest()[:8]}" if is_url else Path(args.source).stem
    slug = _slugify(args.slug or default_slug)
    ref_dir = args.outdir.resolve() / slug
    frames_dir = args.outdir.resolve() / "referans-kareleri" / slug

    try:
        video_path = _download_url(args.source, ref_dir) if is_url else Path(args.source).resolve()
        if not video_path.is_file():
            raise RuntimeError(f"Video bulunamadi: {video_path}")
        meta = _probe_meta(ffprobe_bin, video_path)
        cuts = _detect_scene_cuts(ffmpeg_bin, video_path)
        strip_path, frames = _extract_strip_and_frames(
            ffmpeg_bin, video_path, ref_dir, frames_dir, meta["duration_s"], cuts, args.interval, max(1, args.max_frames)
        )
        note_path = ref_dir / "referans-notu.md"
        _write_note(note_path, slug, args.source, meta, cuts, strip_path, frames)

        if args.transcribe:
            tr_script = Path(__file__).resolve().parent / "transcribe.py"
            subprocess.run([sys.executable, str(tr_script), str(video_path), slug, "--lang", args.lang, "--outdir", str(ref_dir)], check=False)

        payload = {
            "slug": slug,
            "video": str(video_path),
            "meta": meta,
            "scene_cuts": cuts,
            "strip": str(strip_path),
            "keyframes": [str(p) for _, p in frames],
            "note": str(note_path),
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Referans cikarildi ({len(frames)} kare, {len(cuts)} kesim): {note_path}")
        return 0
    except RuntimeError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
