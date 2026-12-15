#!/usr/bin/env python3
"""qc_gate.py — Fail-closed broadcast & YouTube quality gate for rendered videos.

Checks:
  1. Container & streams via ffprobe (duration, resolution, VFR vs CFR, A/V drift)
  2. Loudness via ffmpeg ebur128 (integrated LUFS & true peak dBTP)
  3. Visual anomalies (blackdetect >=0.5s, freezedetect >=2.0s)
  4. Content integrity (audio dropouts <= -80dBFS, flash frames, flat first frame)
  5. Optional 3x2 visual contact sheet with 9:16 safe-zone danger overlay

Usage:
  python scripts/qc_gate.py final.mp4 --profile youtube --contact-sheet qc.jpg --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from qc_checks import (
    PROFILE_TARGETS,
    ContentCheckReport,
    LoudnessReport,
    ProbeReport,
    Profile,
    QCError,
    generate_contact_sheet,
    require_bin,
    run_content_checks,
    run_ebur128,
    run_probe,
    run_visual_anomalies,
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_lufs_range(raw: str) -> tuple[float, float]:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise QCError("INVALID_LUFS_RANGE", f"Invalid --lufs-range '{raw}'; expected 'min,max' (e.g. -16,-14)")
    lo, hi = float(parts[0]), float(parts[1])
    if lo > hi:
        lo, hi = hi, lo
    return lo, hi


def evaluate_failures(
    probe: ProbeReport,
    loudness: LoudnessReport | None,
    blacks: list[tuple[float, float]],
    freezes: list[float],
    content: ContentCheckReport | None,
    profile: Profile,
    expected_duration: float | None,
    expected_fps: float | None = None,
    expected_res: str | None = None,
    lufs_range: tuple[float, float] | None = None,
) -> list[str]:
    failures: list[str] = []
    if probe.duration_s <= 0:
        failures.append("[INVALID_DURATION] Video duration is <= 0s.")
    if expected_duration is not None:
        tol = max(1.5 / probe.fps_avg, 0.05) if probe.fps_avg > 0 else 0.1
        if abs(probe.duration_s - expected_duration) > tol:
            failures.append(f"[DURATION_MISMATCH] actual={probe.duration_s}s, expected={expected_duration}s (tol={tol:.3f}s)")
    if probe.is_vfr:
        failures.append(f"[VFR_DETECTED] avg_fps={probe.fps_avg}, r_fps={probe.fps_r}; CFR conversion required.")
    if expected_fps is not None and abs(probe.fps_avg - expected_fps) > 0.05:
        failures.append(f"[FPS_MISMATCH] actual={probe.fps_avg}fps, expected={expected_fps}fps")
    actual_res = f"{probe.width}x{probe.height}"
    if expected_res is not None and actual_res != expected_res:
        failures.append(f"[RES_MISMATCH] actual={actual_res}, expected={expected_res}")
    if profile == "shorts" and probe.width >= probe.height:
        failures.append(f"[SHORTS_NOT_VERTICAL] Shorts must be vertical (height > width), got {actual_res}")
    if probe.av_drift_s is not None and probe.av_drift_s > 0.08:
        failures.append(f"[AV_DRIFT_HIGH] A/V duration drift {probe.av_drift_s}s (> 0.08s)")

    if loudness is None:
        failures.append("[NO_AUDIO_STREAM] No audio stream found; loudness could not be measured.")
    else:
        _, tol_lufs, prof_max_tp = PROFILE_TARGETS[profile]
        if lufs_range is not None:
            lufs_min, lufs_max = lufs_range
            if not (lufs_min <= loudness.integrated_lufs <= lufs_max):
                failures.append(
                    f"[LUFS_OUT_OF_RANGE] {loudness.integrated_lufs:.1f} LUFS (allowed [{lufs_min:.1f}, {lufs_max:.1f}])"
                )
        elif abs(loudness.integrated_lufs - loudness.target_lufs) > tol_lufs:
            failures.append(
                f"[LUFS_OUT_OF_RANGE] {loudness.integrated_lufs:.1f} LUFS (target {loudness.target_lufs:.1f} +/- {tol_lufs:.1f})"
            )
        max_tp = loudness.max_true_peak_dbtp if loudness.max_true_peak_dbtp is not None else prof_max_tp
        if loudness.true_peak_dbtp > max_tp:
            failures.append(f"[TRUE_PEAK_EXCEEDED] {loudness.true_peak_dbtp:.2f} dBTP (> {max_tp:.1f})")

    if blacks:
        failures.append(f"[BLACK_SEGMENTS] Found {len(blacks)} black segment(s) >=0.5s: {blacks[:3]}")
    if freezes:
        failures.append(f"[FREEZE_FRAMES] Found {len(freezes)} frozen frame(s) >=2.0s: {freezes[:3]}")
    if content is not None:
        if content.flat_first_frame:
            failures.append(f"[FLAT_FIRST_FRAME] First frame is flat/blank (YAVG={content.first_frame_yavg}, YRANGE={content.first_frame_yrange})")
        if content.audio_dropouts:
            failures.append(f"[AUDIO_DROPOUTS] Found {len(content.audio_dropouts)} dropout(s) <=-80dBFS: {content.audio_dropouts[:3]}")
        if content.flash_frames:
            failures.append(f"[FLASH_FRAMES] Found {len(content.flash_frames)} short black flash frame(s): {content.flash_frames[:3]}")
    return failures


def _normalize_argv(argv: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--lufs-range" and i + 1 < len(argv):
            out.append(f"--lufs-range={argv[i + 1]}")
            i += 2
        else:
            out.append(argv[i])
            i += 1
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY Broadcast & YouTube QC Gate v2")
    parser.add_argument("video", type=Path, help="Video file path (MP4/MKV/MOV)")
    parser.add_argument("--channel", type=Path, default=None, help="Optional locked channel.json contract")
    parser.add_argument("--profile", choices=["youtube", "shorts", "podcast"], default=None)
    parser.add_argument("--expected-duration", type=float, default=None, help="Expected EDL duration (s)")
    parser.add_argument("--expected-fps", type=float, default=None, help="Expected constant FPS (e.g. 30)")
    parser.add_argument("--expected-res", default=None, help="Expected resolution WxH (e.g. 1920x1080)")
    parser.add_argument("--lufs-range", default=None, help="Allowed LUFS range min,max (e.g. -16,-14)")
    parser.add_argument("--contact-sheet", type=Path, default=None, help="Output path for 3x2 contact sheet")
    parser.add_argument("--out-report", type=Path, default=None, help="Write JSON report to file")
    parser.add_argument(
        "--safe-zone",
        choices=["auto", "none", "universal", "tiktok", "reels", "shorts"],
        default="auto",
        help="9:16 safe-zone overlay on contact sheet (auto: universal for shorts)",
    )
    parser.add_argument("--skip-visual-scan", action="store_true", help="Skip blackdetect/freezedetect")
    parser.add_argument("--skip-content-checks", action="store_true", help="Skip audio dropout/flash/first-frame checks")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(_normalize_argv(sys.argv[1:]))

    try:
        ch_data: dict = {}
        if args.channel is not None:
            ch_path = args.channel.resolve()
            if not ch_path.is_file():
                raise QCError("CHANNEL_NOT_FOUND", f"Channel config not found: {ch_path}")
            ch_data = json.loads(ch_path.read_text(encoding="utf-8-sig"))

        ch_video = ch_data.get("video") or {}
        ch_audio = ch_data.get("audio") or {}
        profile: Profile = args.profile or ch_video.get("profile") or "youtube"
        expected_fps = args.expected_fps if args.expected_fps is not None else ch_video.get("fps")
        expected_res = args.expected_res
        if expected_res is None and ch_video.get("width") and ch_video.get("height"):
            expected_res = f"{int(ch_video['width'])}x{int(ch_video['height'])}"
        lufs_range: tuple[float, float] | None = None
        if args.lufs_range:
            lufs_range = _parse_lufs_range(args.lufs_range)
        elif "lufs_min" in ch_audio and "lufs_max" in ch_audio:
            lufs_range = (float(ch_audio["lufs_min"]), float(ch_audio["lufs_max"]))
        max_tp = float(ch_audio["true_peak_max"]) if "true_peak_max" in ch_audio else None

        if not args.video.is_file():
            raise QCError("FILE_NOT_FOUND", f"Media file not found: {args.video}")
        ffmpeg_bin = require_bin("ffmpeg")
        ffprobe_bin = require_bin("ffprobe")

        probe = run_probe(ffprobe_bin, args.video)
        has_audio = probe.audio_sample_rate is not None
        target_mid = ((lufs_range[0] + lufs_range[1]) / 2.0) if lufs_range else None
        loudness = run_ebur128(ffmpeg_bin, args.video, profile, target_lufs=target_mid, max_tp=max_tp) if has_audio else None
        blacks, freezes = ([], []) if args.skip_visual_scan else run_visual_anomalies(ffmpeg_bin, args.video)
        content = None if args.skip_content_checks else run_content_checks(ffmpeg_bin, args.video, has_audio)

        resolved_safe = (
            None
            if args.safe_zone == "none"
            else ("universal" if (args.safe_zone == "auto" and profile == "shorts") else (None if args.safe_zone == "auto" else args.safe_zone))
        )
        if args.contact_sheet is not None:
            generate_contact_sheet(ffmpeg_bin, args.video, args.contact_sheet, probe.duration_s, resolved_safe)

        failures = evaluate_failures(
            probe, loudness, blacks, freezes, content, profile, args.expected_duration,
            expected_fps=float(expected_fps) if expected_fps is not None else None,
            expected_res=expected_res,
            lufs_range=lufs_range,
        )
        passed = len(failures) == 0

        payload = {
            "passed": passed,
            "profile": profile,
            "file": str(args.video),
            "input_sha256": _sha256_file(args.video),
            "expected_fps": expected_fps,
            "expected_res": expected_res,
            "lufs_range": list(lufs_range) if lufs_range else None,
            "probe": asdict(probe),
            "loudness": asdict(loudness) if loudness else None,
            "black_segments": blacks,
            "freeze_starts": freezes,
            "content_checks": asdict(content) if content else None,
            "safe_zone_overlay": resolved_safe,
            "contact_sheet": str(args.contact_sheet) if args.contact_sheet else None,
            "failures": failures,
        }

        if args.out_report is not None:
            args.out_report.parent.mkdir(parents=True, exist_ok=True)
            args.out_report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"[QC {'PASS' if passed else 'FAIL'}] {args.video} ({profile})")
            print(f"  Video: {probe.width}x{probe.height} @ {probe.fps_avg}fps | {probe.duration_s}s | VFR={probe.is_vfr}")
            if loudness:
                print(f"  Audio: {loudness.integrated_lufs:.1f} LUFS | True Peak {loudness.true_peak_dbtp:.2f} dBTP")
            for err in failures:
                print(f"  FAIL: {err}")
        return 0 if passed else 1
    except QCError as exc:
        if args.json:
            print(json.dumps({"passed": False, "error": {"code": exc.code, "message": exc.message}}, ensure_ascii=False))
        else:
            print(f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
