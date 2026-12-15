#!/usr/bin/env python3
"""detect_highlights.py — Cross-platform highlight detector (audio RMS + scene cuts + optional ASR).

Replaces detect_highlights.sh for Windows PowerShell & Linux/macOS parity.

Usage:
  python scripts/detect_highlights.py <video-file> [threshold]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXCITEMENT_WORDS: dict[str, int] = {
    # English
    "oh my god": 85, "no way": 82, "let's go": 80, "holy shit": 90,
    "holy crap": 85, "insane": 82, "crazy": 78, "what the": 80,
    "clutch": 85, "woah": 78, "wow": 75, "unbelievable": 85,
    "oh no": 75, "are you kidding": 82,
    # Turkish
    "inanılmaz": 84, "olamaz": 82, "yok artık": 85, "efsane": 82,
    "çok iyi": 78, "şaka mı": 82, "mükemmel": 78, "gerçekten mi": 76,
    "dikkat": 72, "asıl mesele": 75, "burası kritik": 80,
}


def probe_duration(ffprobe_bin: str, video: Path) -> float:
    res = subprocess.run(
        [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return float((res.stdout or "0").strip())
    except ValueError:
        return 0.0


def analyze_rms_and_scenes(ffmpeg_bin: str, video: Path, work_dir: Path) -> tuple[list[dict], list[float]]:
    rms_file = work_dir / "rms.txt"
    # Run inside work_dir so filtergraph file=rms.txt needs no Windows drive-colon escaping.
    subprocess.run(
        [
            ffmpeg_bin, "-y", "-v", "error", "-i", str(video),
            "-af", "astats=metadata=1:reset=44100,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=rms.txt",
            "-vn", "-f", "null", os.devnull,
        ],
        cwd=work_dir,
        capture_output=True,
        text=True,
        check=False,
    )

    scene_proc = subprocess.run(
        [
            ffmpeg_bin, "-v", "info", "-i", str(video),
            "-vf", "select='gt(scene,0.35)',showinfo",
            "-vsync", "vfr", "-f", "null", os.devnull,
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    rms_data: list[dict] = []
    if rms_file.is_file():
        cur_time = 0.0
        for raw in rms_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if "pts_time:" in line:
                m = re.search(r"pts_time:([\d.]+)", line)
                if m:
                    cur_time = float(m.group(1))
            elif "lavfi.astats.Overall.RMS_level" in line and "=" in line:
                try:
                    rms_val = float(line.rsplit("=", 1)[-1])
                    rms_data.append({"time": cur_time, "rms": rms_val})
                except ValueError:
                    pass

    scene_times: list[float] = []
    for line in scene_proc.stderr.splitlines():
        if "pts_time:" in line:
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                scene_times.append(float(m.group(1)))

    return rms_data, scene_times


def optional_whisper_segments(ffmpeg_bin: str, video: Path, work_dir: Path, lang: str) -> list[dict]:
    if importlib.util.find_spec("faster_whisper") is None:
        return []
    wav_path = work_dir / "audio.wav"
    res = subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-i", str(video), "-ar", "16000", "-ac", "1", "-f", "wav", str(wav_path)],
        capture_output=True,
        check=False,
    )
    if res.returncode != 0 or not wav_path.is_file():
        return []
    try:
        from faster_whisper import WhisperModel

        model = WhisperModel("tiny", device="auto", compute_type="auto")
        segs, _ = model.transcribe(str(wav_path), language=lang, vad_filter=True)
        return [{"start": s.start, "text": s.text.strip()} for s in segs]
    except Exception:
        return []


def score_and_cluster(
    rms_data: list[dict],
    scene_times: list[float],
    segments: list[dict],
    threshold: int,
) -> list[dict]:
    highlights: list[dict] = []
    valid_rms = [d["rms"] for d in rms_data if d["rms"] > -100]
    if valid_rms:
        mean_rms = sum(valid_rms) / len(valid_rms)
        std_rms = (sum((x - mean_rms) ** 2 for x in valid_rms) / len(valid_rms)) ** 0.5
        for d in rms_data:
            if d["rms"] <= -100:
                continue
            z = (d["rms"] - mean_rms) / std_rms if std_rms > 0 else 0.0
            score = min(100, max(0, int(50 + z * 25)))
            near_scene = any(abs(d["time"] - st) < 3.0 for st in scene_times)
            if near_scene:
                score = min(100, score + 10)
            if score >= threshold:
                entry = {"timestamp": round(d["time"], 1), "score": score, "rms_db": round(d["rms"], 1), "type": "audio_peak"}
                if near_scene:
                    entry["scene_change"] = True
                highlights.append(entry)

    for seg in segments:
        txt = (seg.get("text") or "").strip()
        low = txt.lower()
        if not low:
            continue
        best_score, matched = 0, ""
        for kw, kw_score in EXCITEMENT_WORDS.items():
            if kw in low and kw_score > best_score:
                best_score, matched = kw_score, kw
        if best_score >= threshold:
            highlights.append({
                "timestamp": round(float(seg.get("start", 0.0)), 1),
                "score": best_score,
                "text": txt,
                "keyword": matched,
                "type": "keyword",
            })

    highlights.sort(key=lambda x: x["timestamp"])
    clusters: list[dict] = []
    for h in highlights:
        if not clusters or h["timestamp"] - clusters[-1]["timestamp"] > 5.0:
            clusters.append(h)
        else:
            existing = clusters[-1]
            types = set(existing.get("type", "").split("+")) | {h.get("type", "")}
            if h["score"] > existing["score"]:
                h["type"] = "+".join(sorted(t for t in types if t))
                clusters[-1] = h
            else:
                existing["type"] = "+".join(sorted(t for t in types if t))
                if len(types) > 1:
                    existing["score"] = min(100, existing["score"] + 5)
    return clusters


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a video for highlight timestamps")
    parser.add_argument("video", type=Path, help="Input video file")
    parser.add_argument("threshold", nargs="?", type=int, default=int(os.environ.get("CLIPPER_THRESHOLD", "70")), help="Min score 0-100 (default: 70)")
    parser.add_argument("--lang", default="tr", help="Whisper language when available (default: tr)")
    parser.add_argument("--no-asr", action="store_true", help="Skip optional Whisper keyword scan")
    args = parser.parse_args()

    video = args.video.resolve()
    if not video.is_file():
        print(f"HATA: Dosya bulunamadi: {video}", file=sys.stderr)
        return 1

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        print("HATA: ffmpeg ve ffprobe gerekli.", file=sys.stderr)
        return 1

    dur = probe_duration(ffprobe_bin, video)
    with tempfile.TemporaryDirectory(prefix="contenty_hl_") as tmp:
        work_dir = Path(tmp)
        rms_data, scene_times = analyze_rms_and_scenes(ffmpeg_bin, video, work_dir)
        segments = [] if args.no_asr else optional_whisper_segments(ffmpeg_bin, video, work_dir, args.lang)

    clusters = score_and_cluster(rms_data, scene_times, segments, args.threshold)
    payload = {
        "video_duration": round(dur, 2),
        "threshold": args.threshold,
        "total_highlights": len(clusters),
        "analysis": {
            "rms_samples": len(rms_data),
            "scene_changes": len(scene_times),
            "whisper_available": bool(segments),
        },
        "highlights": clusters,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
