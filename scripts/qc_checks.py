#!/usr/bin/env python3
"""qc_checks.py — FFprobe, EBU R128 loudness, content anomaly, and safe-zone sheet helpers."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Profile = Literal["youtube", "shorts", "podcast"]

PROFILE_TARGETS: dict[Profile, tuple[float, float, float]] = {
    "youtube": (-14.0, 1.5, -1.0),
    "shorts": (-14.0, 1.5, -1.0),
    "podcast": (-16.0, 1.5, -1.0),
}

# Normalized danger-zone drawbox rectangles (x, y, w, h) on vertical 9:16 frames
SAFE_ZONE_BOXES: dict[str, list[tuple[float, float, float, float]]] = {
    "universal": [(0.0, 0.0, 1.0, 0.15), (0.0, 0.65, 1.0, 0.35), (0.722, 0.15, 0.278, 0.50)],
    "tiktok": [(0.0, 0.0, 1.0, 0.125), (0.0, 0.656, 1.0, 0.344), (0.833, 0.125, 0.167, 0.531)],
    "reels": [(0.0, 0.0, 1.0, 0.13), (0.0, 0.78, 1.0, 0.22), (0.86, 0.13, 0.14, 0.65)],
    "shorts": [(0.0, 0.0, 1.0, 0.10), (0.0, 0.80, 1.0, 0.20), (0.833, 0.10, 0.167, 0.70)],
}


class QCError(RuntimeError):
    """Structured QC gate execution error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ProbeReport:
    duration_s: float
    width: int
    height: int
    fps_avg: float
    fps_r: float
    is_vfr: bool
    audio_sample_rate: int | None
    audio_channels: int | None
    av_drift_s: float | None


@dataclass(frozen=True)
class LoudnessReport:
    integrated_lufs: float
    true_peak_dbtp: float
    target_lufs: float
    max_true_peak_dbtp: float


@dataclass(frozen=True)
class ContentCheckReport:
    audio_dropouts: list[tuple[float, float]]
    flash_frames: list[tuple[float, float]]
    flat_first_frame: bool
    first_frame_yavg: float | None
    first_frame_yrange: float | None


def require_bin(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise QCError("MISSING_BINARY", f"Required binary not found on PATH: {name}")
    return path


def _parse_rate(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d != 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate_str)
    except ValueError:
        return 0.0


def run_probe(ffprobe_bin: str, video_path: Path) -> ProbeReport:
    proc = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0:
        raise QCError("FFPROBE_FAILED", proc.stderr.strip() or "ffprobe failed")
    data = json.loads(proc.stdout)
    fmt_dur = float(data.get("format", {}).get("duration") or 0.0)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise QCError("NO_VIDEO_STREAM", "No video stream found in media file")
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps_avg = _parse_rate(v_stream.get("avg_frame_rate"))
    fps_r = _parse_rate(v_stream.get("r_frame_rate"))
    is_vfr = fps_avg > 0 and fps_r > 0 and abs(fps_avg - fps_r) / max(fps_avg, fps_r) > 0.02
    v_dur = float(v_stream.get("duration") or fmt_dur)
    a_dur = float(a_stream.get("duration") or fmt_dur) if a_stream else None
    drift = round(abs(v_dur - a_dur), 4) if a_dur is not None else None
    return ProbeReport(
        duration_s=round(fmt_dur, 3),
        width=int(v_stream.get("width") or 0),
        height=int(v_stream.get("height") or 0),
        fps_avg=round(fps_avg, 3),
        fps_r=round(fps_r, 3),
        is_vfr=is_vfr,
        audio_sample_rate=int(a_stream["sample_rate"]) if a_stream and a_stream.get("sample_rate") else None,
        audio_channels=int(a_stream["channels"]) if a_stream and a_stream.get("channels") else None,
        av_drift_s=drift,
    )


def run_ebur128(
    ffmpeg_bin: str,
    video_path: Path,
    profile: Profile = "youtube",
    target_lufs: float | None = None,
    max_tp: float | None = None,
) -> LoudnessReport:
    prof_target, _, prof_tp = PROFILE_TARGETS[profile]
    resolved_target = prof_target if target_lufs is None else target_lufs
    resolved_max_tp = prof_tp if max_tp is None else max_tp
    proc = subprocess.run(
        [ffmpeg_bin, "-nostats", "-i", str(video_path), "-af", "ebur128=peak=true", "-f", "null", os.devnull],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0:
        raise QCError("EBUR128_FAILED", proc.stderr[-400:].strip())
    lines = proc.stderr.splitlines()
    summary_idx = next((i for i in range(len(lines) - 1, -1, -1) if "Summary:" in lines[i]), None)
    tail = "\n".join(lines[summary_idx:]) if summary_idx is not None else proc.stderr[-800:]
    m_i = re.search(r"\bI:\s*([-\d.]+)\s*LUFS", tail)
    m_tp = re.search(r"\bPeak:\s*([-\d.]+)\s*dBFS", tail)
    if not m_i or not m_tp:
        raise QCError("EBUR128_PARSE_ERROR", "Failed to parse ffmpeg ebur128 summary")
    return LoudnessReport(
        integrated_lufs=float(m_i.group(1)),
        true_peak_dbtp=float(m_tp.group(1)),
        target_lufs=resolved_target,
        max_true_peak_dbtp=resolved_max_tp,
    )


def run_visual_anomalies(ffmpeg_bin: str, video_path: Path) -> tuple[list[tuple[float, float]], list[float]]:
    proc = subprocess.run(
        [
            ffmpeg_bin, "-nostats", "-i", str(video_path),
            "-vf", "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=0.003:d=2.0",
            "-an", "-f", "null", os.devnull,
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0:
        raise QCError("VISUAL_SCAN_FAILED", proc.stderr[-400:].strip())
    blacks: list[tuple[float, float]] = []
    freezes: list[float] = []
    for line in proc.stderr.splitlines():
        mb = re.search(r"black_start:([-\d.]+)\s+black_end:([-\d.]+)", line)
        if mb:
            blacks.append((float(mb.group(1)), float(mb.group(2))))
        mf = re.search(r"freeze_start:\s*([-\d.]+)", line)
        if mf:
            freezes.append(float(mf.group(1)))
    return blacks, freezes


def run_content_checks(ffmpeg_bin: str, video_path: Path, has_audio: bool) -> ContentCheckReport:
    dropouts: list[tuple[float, float]] = []
    if has_audio:
        p_aud = subprocess.run(
            [ffmpeg_bin, "-nostats", "-i", str(video_path), "-af", "silencedetect=noise=-80dB:d=0.35", "-vn", "-f", "null", os.devnull],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if p_aud.returncode != 0:
            raise QCError("CONTENT_AUDIO_SCAN_FAILED", p_aud.stderr[-400:].strip())
        cur_start: float | None = None
        for line in p_aud.stderr.splitlines():
            ms = re.search(r"silence_start:\s*([-\d.]+)", line)
            if ms:
                cur_start = float(ms.group(1))
            me = re.search(r"silence_end:\s*([-\d.]+)", line)
            if me and cur_start is not None:
                dropouts.append((round(cur_start, 3), round(float(me.group(1)), 3)))
                cur_start = None

    p_flash = subprocess.run(
        [ffmpeg_bin, "-nostats", "-i", str(video_path), "-vf", "blackdetect=d=0.02:pix_th=0.10", "-an", "-f", "null", os.devnull],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if p_flash.returncode != 0:
        raise QCError("CONTENT_FLASH_SCAN_FAILED", p_flash.stderr[-400:].strip())
    flashes: list[tuple[float, float]] = []
    for line in p_flash.stderr.splitlines():
        mb = re.search(r"black_start:([-\d.]+)\s+black_end:([-\d.]+)", line)
        if mb:
            s, e = float(mb.group(1)), float(mb.group(2))
            if 0.02 <= (e - s) < 0.25:
                flashes.append((round(s, 3), round(e, 3)))

    p_first = subprocess.run(
        [ffmpeg_bin, "-v", "error", "-i", str(video_path), "-vf", "trim=end_frame=1,signalstats,metadata=print:file=-", "-an", "-f", "null", os.devnull],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if p_first.returncode != 0:
        raise QCError("CONTENT_FIRST_FRAME_FAILED", p_first.stderr[-400:].strip())
    yavg, ymin, ymax = None, None, None
    for line in p_first.stdout.splitlines():
        if line.startswith("frame:") and not line.startswith("frame:0"):
            break
        if "signalstats.YAVG=" in line:
            yavg = float(line.rsplit("=", 1)[-1])
        elif "signalstats.YMIN=" in line:
            ymin = float(line.rsplit("=", 1)[-1])
        elif "signalstats.YMAX=" in line:
            ymax = float(line.rsplit("=", 1)[-1])
    yrange = round(ymax - ymin, 2) if (ymax is not None and ymin is not None) else None
    flat = bool((yrange is not None and yrange < 8.0) or (yavg is not None and yavg < 16.0))
    return ContentCheckReport(dropouts, flashes, flat, round(yavg, 2) if yavg is not None else None, yrange)


def generate_contact_sheet(
    ffmpeg_bin: str, video_path: Path, out_path: Path, duration_s: float, safe_zone: str | None = None
) -> None:
    interval = max(duration_s / 6.0, 0.2)
    filters: list[str] = [f"fps=1/{interval:.4f},scale=640:-2"]
    if safe_zone and safe_zone in SAFE_ZONE_BOXES:
        for x, y, w, h in SAFE_ZONE_BOXES[safe_zone]:
            filters.append(f"drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color=red@0.28:t=fill")
    filters.append("tile=3x2")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-i", str(video_path), "-vf", ",".join(filters), "-frames:v", "1", str(out_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0 or not out_path.exists():
        raise QCError("CONTACT_SHEET_FAILED", proc.stderr.strip() or "Tile render failed")
