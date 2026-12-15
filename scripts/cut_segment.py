#!/usr/bin/env python3
"""cut_segment.py — Cut one highlight out of a long video, snapped to word boundaries.

Fills the gap between `detect_highlights.py` (which only reports times) and
`reframe_vertical.py` (which reframes whatever file it is given).

Usage:
  python scripts/cut_segment.py in.mp4 out.mp4 --start 61.2 --end 118.0 [--words 02-cut/x_timed.json]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qc_checks import QCError, require_bin

SNAP_WINDOW_S = 1.0
FADE_S = 0.015


def snap_to_words(start: float, end: float, timed_json: Path, pad: float) -> tuple[float, float]:
    """Move start back to the nearest word start and end forward to the nearest word end."""
    data = json.loads(timed_json.read_text(encoding="utf-8-sig"))
    segments = data.get("segments") if isinstance(data, dict) else data
    words = [w for seg in (segments or []) for w in (seg.get("words") or [])]
    if not words:
        raise QCError("NO_WORD_TIMESTAMPS", f"{timed_json.name} has no word timings; rerun transcribe.py with --words.")
    starts = [float(w["start"]) for w in words if start - SNAP_WINDOW_S <= float(w["start"]) <= start]
    ends = [float(w["end"]) for w in words if end <= float(w["end"]) <= end + SNAP_WINDOW_S]
    snapped_start = max(0.0, (max(starts) if starts else start) - pad)
    snapped_end = (min(ends) if ends else end) + pad
    return round(snapped_start, 3), round(snapped_end, 3)


def main() -> int:
    parser = argparse.ArgumentParser(description="Word-snapped highlight cut", allow_abbrev=False)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=float, required=True, help="Start time (s)")
    parser.add_argument("--end", type=float, required=True, help="End time (s)")
    parser.add_argument("--words", type=Path, default=None, help="transcribe.py *_timed.json with word timestamps")
    parser.add_argument("--pad", type=float, default=0.08, help="Safety margin around the snapped words (s)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        if not args.input.is_file():
            raise QCError("FILE_NOT_FOUND", f"Input not found: {args.input}")
        if args.end <= args.start:
            raise QCError("INVALID_RANGE", f"--end ({args.end}) must be greater than --start ({args.start}).")
        start, end = (snap_to_words(args.start, args.end, args.words, args.pad) if args.words else (args.start, args.end))
        dur = end - start
        args.output.parent.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(
            [require_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
             "-ss", f"{start:.3f}", "-i", str(args.input), "-t", f"{dur:.3f}",
             "-af", f"afade=t=in:st=0:d={FADE_S},afade=t=out:st={max(0.0, dur - FADE_S):.3f}:d={FADE_S}",
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", str(args.output)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if res.returncode != 0:
            raise QCError("CUT_FAILED", res.stderr.strip()[-400:])
    except QCError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message}}) if args.json
              else f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2
    payload = {"ok": True, "output": str(args.output), "start": start, "end": end, "duration": round(dur, 3)}
    print(json.dumps(payload, indent=2) if args.json else f"Cut OK: {args.output} ({start}s -> {end}s, {dur:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
