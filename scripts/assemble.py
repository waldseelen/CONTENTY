#!/usr/bin/env python3
"""assemble.py — Build the long-form video from slide frames + the TTS manifest.

One frame per narration segment: each slide is held for exactly its measured
segment duration (+ `--gap`), so visuals can never drift from the voice. The
result is loudness-mastered through `finalize.py` in the same run.

Usage:
  python scripts/assemble.py --frames 03-graphics/frames --manifest 04-audio/tts/manifest.json \
      --out 05-exports/final.mp4 [--channel channel.json] [--music bed.mp3 --music-gain 0.12]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from finalize import normalize, resolve_target
from qc_checks import QCError, require_bin

ROOM_TONE_AMPLITUDE = 0.0012  # about -58 dBFS pink noise


def build_command(
    ffmpeg_bin: str, frames: list[Path], audio: list[Path], durations: list[float],
    width: int, height: int, fps: int, music: Path | None, music_gain: float, out: Path,
) -> list[str]:
    cmd = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y"]
    for frame, dur in zip(frames, durations):
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(frame)]
    for clip in audio:
        cmd += ["-i", str(clip)]
    n = len(frames)
    parts: list[str] = []
    for i, dur in enumerate(durations):
        parts.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]"
        )
        parts.append(f"[{n + i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f},asetpts=N/SR/TB[a{i}]")
    parts.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][dry]")
    # Room tone under the voice: gaps between segments must never be digital zero (qc_gate AUDIO_DROPOUTS).
    parts.append(f"anoisesrc=color=pink:amplitude={ROOM_TONE_AMPLITUDE}:sample_rate=48000,aformat=channel_layouts=stereo[tone]")
    parts.append("[dry][tone]amix=inputs=2:duration=first:normalize=0[voice]")
    audio_label = "[voice]"
    if music is not None:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        parts.append(f"[{2 * n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_gain}[bed]")
        parts.append("[voice][bed]amix=inputs=2:duration=first:normalize=0[mix]")
        audio_label = "[mix]"
    cmd += [
        "-filter_complex", ";".join(parts), "-map", "[v]", "-map", audio_label,
        "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "pcm_s16le", str(out),
    ]
    return cmd


def main() -> int:
    parser = argparse.ArgumentParser(description="Slides + TTS manifest -> mastered MP4", allow_abbrev=False)
    parser.add_argument("--frames", type=Path, required=True, help="Directory of frame_NN.png / vframe_NN.png")
    parser.add_argument("--manifest", type=Path, required=True, help="tts_local.py manifest.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--channel", type=Path, default=None, help="channel.json (video + audio locks)")
    parser.add_argument("--gap", type=float, default=0.35, help="Silence held after each segment (s)")
    parser.add_argument("--music", type=Path, default=None, help="Optional looping music bed")
    parser.add_argument("--music-gain", type=float, default=0.12)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        ffmpeg_bin = require_bin("ffmpeg")
        ch_video: dict = {}
        if args.channel is not None:
            ch_video = json.loads(args.channel.read_text(encoding="utf-8-sig")).get("video") or {}
        width, height = int(ch_video.get("width", 1920)), int(ch_video.get("height", 1080))
        fps = int(ch_video.get("fps", 30))

        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        if manifest.get("dry_run"):
            raise QCError("DRY_RUN_MANIFEST", "Manifest came from `tts_local.py --dry-run`; there is no audio to assemble.")
        segs = manifest.get("segments") or []
        audio = [args.manifest.parent / str(s["file"]) for s in segs]
        frames = sorted(p for p in args.frames.glob("*.png") if p.name != "contact_sheet.png")
        if not segs:
            raise QCError("EMPTY_MANIFEST", "Manifest has zero segments.")
        if len(frames) != len(segs):
            raise QCError("FRAME_SEGMENT_MISMATCH", f"{len(frames)} frames vs {len(segs)} narration segments; they must be 1:1.")
        missing = [p.name for p in audio if not p.is_file()]
        if missing:
            raise QCError("SEGMENT_FILE_MISSING", f"Missing audio: {missing[:3]}")
        if args.music is not None and not args.music.is_file():
            raise QCError("MUSIC_NOT_FOUND", f"Music bed not found: {args.music}")

        durations = [float(s["duration"]) + args.gap for s in segs]
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="contenty-assemble-") as tmp:
            raw = Path(tmp) / "raw.mkv"
            res = subprocess.run(
                build_command(ffmpeg_bin, frames, audio, durations, width, height, fps, args.music, args.music_gain, raw),
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
            )
            if res.returncode != 0:
                raise QCError("ASSEMBLE_FAILED", res.stderr.strip()[-400:])
            target, max_tp = resolve_target(args.channel, "youtube")
            info = normalize(ffmpeg_bin, raw, args.out, target, max_tp)
    except QCError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message}}) if args.json
              else f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"ERROR [ASSEMBLE_INPUT_INVALID]: {exc}", file=sys.stderr)
        return 2

    payload = {"ok": True, "output": str(args.out), "slides": len(frames), "duration": round(sum(durations), 3), **info}
    print(json.dumps(payload, indent=2) if args.json
          else f"Assemble OK: {args.out} ({len(frames)} slides, {payload['duration']}s, {target:.1f} LUFS)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
