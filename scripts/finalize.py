#!/usr/bin/env python3
"""finalize.py — Two-pass EBU R128 loudness master + optional caption burn-in.

The single place that makes media satisfy the loudness gates in `qc_gate.py` /
`audio_verify.py`. Captions are burned here because they must be the last video
operation (after every crop/overlay).

Usage:
  python scripts/finalize.py in.mp4 out.mp4 [--channel channel.json | --profile youtube|shorts|podcast]
  python scripts/finalize.py short.mp4 short-final.mp4 --ass short.ass --profile shorts
  python scripts/finalize.py seg.wav seg.norm.wav --channel studio/x/channel.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qc_checks import PROFILE_TARGETS, QCError, require_bin

TP_HEADROOM_DB = 0.5  # loudnorm overshoots its TP ceiling slightly; aim below the gate limit
LRA = 11.0


def resolve_target(channel: Path | None, profile: str | None) -> tuple[float, float]:
    """Return (target LUFS, true-peak ceiling) from a channel lock or a QC profile."""
    if channel is not None:
        audio = (json.loads(channel.read_text(encoding="utf-8-sig")).get("audio")) or {}
        if "lufs_min" in audio and "lufs_max" in audio:
            mid = (float(audio["lufs_min"]) + float(audio["lufs_max"])) / 2.0
            return mid, float(audio.get("true_peak_max", -1.0))
    target, _tol, max_tp = {str(k): v for k, v in PROFILE_TARGETS.items()}[profile or "youtube"]
    return target, max_tp


def measure(ffmpeg_bin: str, src: Path, target: float, tp: float) -> dict:
    """Loudnorm pass 1: measure input loudness."""
    res = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(src), "-vn",
         "-af", f"loudnorm=I={target}:TP={tp}:LRA={LRA}:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, re.DOTALL)
    if res.returncode != 0 or not match:
        raise QCError("LOUDNORM_MEASURE_FAILED", f"Could not measure loudness of {src.name}: {res.stderr.strip()[-300:]}")
    data = json.loads(match.group(0))
    if not math.isfinite(float(data["input_i"])):
        raise QCError("SILENT_INPUT", f"{src.name} has no measurable loudness (silent or too short).")
    return data


def normalize(
    ffmpeg_bin: str, src: Path, dst: Path, target: float, max_tp: float, ass: Path | None = None
) -> dict:
    """Loudnorm pass 2 (linear) into `dst`. Video is stream-copied unless captions are burned."""
    tp = max_tp - TP_HEADROOM_DB
    m = measure(ffmpeg_bin, src, target, tp)
    af = (
        f"loudnorm=I={target}:TP={tp}:LRA={LRA}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
        f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    )
    is_audio_only = dst.suffix.lower() in (".wav", ".mp3", ".flac", ".m4a")
    cmd = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src.resolve())]
    cwd = None
    if is_audio_only:
        cmd += ["-vn", "-af", af, "-ar", "48000"]
    else:
        if ass is not None:
            # Run from the subtitle's folder so the filter gets a bare filename (no Windows drive-colon escaping).
            cwd = str(ass.resolve().parent)
            name = ass.name.replace("'", r"\'")
            cmd += ["-vf", f"subtitles='{name}'", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
        else:
            cmd += ["-c:v", "copy"]
        cmd += ["-af", af, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd.append(str(dst.resolve()))
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, cwd=cwd)
    if res.returncode != 0:
        raise QCError("FINALIZE_FAILED", res.stderr.strip()[-400:])
    return {"input_lufs": float(m["input_i"]), "target_lufs": target, "true_peak_ceiling": tp, "captions_burned": ass is not None}


def main() -> int:
    parser = argparse.ArgumentParser(description="Two-pass loudness master + optional caption burn-in", allow_abbrev=False)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--channel", type=Path, default=None, help="channel.json (audio.lufs_min/lufs_max/true_peak_max)")
    parser.add_argument("--profile", choices=sorted(PROFILE_TARGETS), default=None)
    parser.add_argument("--ass", type=Path, default=None, help="Burn this .ass/.srt subtitle file (re-encodes video)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        if not args.input.is_file():
            raise QCError("FILE_NOT_FOUND", f"Input not found: {args.input}")
        if args.input.resolve() == args.output.resolve():
            raise QCError("IN_PLACE_REFUSED", "Output must differ from input (never overwrite source media).")
        if args.ass is not None and not args.ass.is_file():
            raise QCError("SUBTITLE_NOT_FOUND", f"Subtitle file not found: {args.ass}")
        target, max_tp = resolve_target(args.channel, args.profile)
        info = normalize(require_bin("ffmpeg"), args.input, args.output, target, max_tp, args.ass)
    except QCError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message}}) if args.json
              else f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2
    payload = {"ok": True, "output": str(args.output), **info}
    print(json.dumps(payload, indent=2) if args.json
          else f"Finalize OK: {args.output} ({info['input_lufs']:.1f} -> {target:.1f} LUFS, captions={info['captions_burned']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
