#!/usr/bin/env python3
"""reframe_vertical.py — Cross-platform 16:9 -> 9:16 / 4:5 / 1:1 reframing & plan sidecar.

Supports zero-dep deterministic modes (`blur_pad`, `letterbox`, `center_crop`, `split_dual`)
plus optional YOLO/OpenCV subject tracking (`--mode track` with `requirements-reframe.txt`),
VFR->CFR pre-normalization, OS HW encoder auto-detection, and `--plan-only` Director Gate JSON.

Usage:
  python scripts/reframe_vertical.py in.mp4 --ratio 9:16 --plan-only plan.json --json
  python scripts/reframe_vertical.py in.mp4 out_9x16.mp4 --ratio 9:16 --mode blur_pad --json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

RATIOS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
}


def _require_bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        print(f"HATA: {name} bulunamadi.", file=sys.stderr)
        sys.exit(2)
    return p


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


def probe_video(ffprobe_bin: str, video: Path) -> dict:
    res = subprocess.run(
        [ffprobe_bin, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "ffprobe failed")
    data = json.loads(res.stdout)
    dur = float(data.get("format", {}).get("duration") or 0.0)
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vs:
        raise RuntimeError("Video akisi bulunamadi")
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    avg_fps = _parse_rate(vs.get("avg_frame_rate"))
    r_fps = _parse_rate(vs.get("r_frame_rate"))
    is_vfr = avg_fps > 0 and r_fps > 0 and abs(avg_fps - r_fps) / max(avg_fps, r_fps) > 0.02
    return {
        "duration_s": round(dur, 3),
        "width": int(vs.get("width") or 0),
        "height": int(vs.get("height") or 0),
        "avg_fps": round(avg_fps, 3),
        "r_fps": round(r_fps, 3),
        "is_vfr": is_vfr,
        "has_audio": has_audio,
    }


def pick_encoder(ffmpeg_bin: str, requested: str) -> str:
    if requested != "auto":
        return requested
    cands = (
        ["h264_videotoolbox", "libx264"]
        if platform.system() == "Darwin"
        else ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"]
    )
    for enc in cands:
        if enc == "libx264":
            return enc
        probe = subprocess.run(
            [ffmpeg_bin, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05", "-c:v", enc, "-f", "null", os.devnull],
            capture_output=True, check=False,
        )
        if probe.returncode == 0:
            return enc
    return "libx264"


def detect_scenes(ffmpeg_bin: str, video: Path, duration_s: float) -> list[tuple[float, float]]:
    if duration_s <= 0:
        raise RuntimeError(f"Gecersiz video suresi: {duration_s}s")
    proc = subprocess.run(
        [ffmpeg_bin, "-v", "info", "-i", str(video), "-vf", "select='gt(scene,0.35)',showinfo", "-fps_mode", "vfr", "-f", "null", os.devnull],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-400:].strip() or f"Scene detect failed ({proc.returncode})")
    cuts: list[float] = [0.0]
    for line in proc.stderr.splitlines():
        if "pts_time:" in line:
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                t = float(m.group(1))
                if t - cuts[-1] >= 0.5 and duration_s - t >= 0.5:
                    cuts.append(round(t, 3))
    cuts.append(round(duration_s, 3))
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1) if cuts[i + 1] > cuts[i]]


def _track_scene_boxes(video: Path, scenes: list[tuple[float, float]], src_w: int, src_h: int, dst_w: int, dst_h: int) -> list[dict]:
    import cv2  # type: ignore
    from ultralytics import YOLO  # type: ignore

    model = YOLO("yolo11n-seg.pt")
    cap = cv2.VideoCapture(str(video))
    crop_w = min(src_w, int(round(src_h * (dst_w / dst_h))))
    crop_w -= crop_w % 2
    crop_h = src_h - (src_h % 2)
    plan_scenes: list[dict] = []

    try:
        for st, en in scenes:
            mid_ms = ((st + en) / 2.0) * 1000.0
            cap.set(cv2.CAP_PROP_POS_MSEC, mid_ms)
            ok, frame = cap.read()
            if not ok or frame is None:
                cx = max(0, (src_w - crop_w) // 2)
                plan_scenes.append({"start": st, "end": en, "mode": "center_crop", "crop_x": cx, "crop_y": 0, "crop_w": crop_w, "crop_h": crop_h, "reason": "frame_read_fallback"})
                continue
            preds = model(frame, classes=[0], verbose=False)
            boxes = preds[0].boxes.xyxy.cpu().numpy() if preds and preds[0].boxes is not None else []
            if len(boxes) == 0:
                plan_scenes.append({"start": st, "end": en, "mode": "blur_pad", "crop_x": 0, "crop_y": 0, "crop_w": src_w, "crop_h": src_h, "reason": "no_person_detected"})
                continue
            min_x = float(min(b[0] for b in boxes))
            max_x = float(max(b[2] for b in boxes))
            if (max_x - min_x) > crop_w * 0.95:
                plan_scenes.append({"start": st, "end": en, "mode": "letterbox", "crop_x": 0, "crop_y": 0, "crop_w": src_w, "crop_h": src_h, "reason": "multi_subject_wide"})
                continue
            center_x = (min_x + max_x) / 2.0
            cx = int(max(0, min(src_w - crop_w, round(center_x - crop_w / 2.0))))
            cx -= cx % 2
            plan_scenes.append({"start": st, "end": en, "mode": "track", "crop_x": cx, "crop_y": 0, "crop_w": crop_w, "crop_h": crop_h, "reason": "subject_tracked"})
    finally:
        cap.release()
    return plan_scenes


def build_plan(ffmpeg_bin: str, video: Path, meta: dict, ratio: str, mode: str) -> dict:
    dst_w, dst_h = RATIOS[ratio]
    src_w, src_h, dur = meta["width"], meta["height"], meta["duration_s"]
    resolved_mode = "blur_pad" if mode == "auto" else mode
    scenes = detect_scenes(ffmpeg_bin, video, dur)

    if resolved_mode == "track":
        has_cv = importlib.util.find_spec("ultralytics") is not None and importlib.util.find_spec("cv2") is not None
        if not has_cv:
            raise RuntimeError("`--mode track` icin `pip install -r requirements-reframe.txt` gerekir (veya `--mode blur_pad` kullan).")
        plan_scenes = _track_scene_boxes(video, scenes, src_w, src_h, dst_w, dst_h)
    else:
        crop_w = min(src_w, int(round(src_h * (dst_w / dst_h))))
        crop_w -= crop_w % 2
        crop_h = src_h - (src_h % 2)
        cx = max(0, (src_w - crop_w) // 2)
        cx -= cx % 2
        plan_scenes = [
            {
                "start": st,
                "end": en,
                "mode": resolved_mode,
                "crop_x": cx if resolved_mode == "center_crop" else 0,
                "crop_y": 0,
                "crop_w": crop_w if resolved_mode == "center_crop" else src_w,
                "crop_h": crop_h if resolved_mode == "center_crop" else src_h,
                "reason": f"deterministic_{resolved_mode}",
            }
            for st, en in scenes
        ]

    return {
        "schema_version": "1.0.0",
        "input": str(video),
        "ratio": ratio,
        "target_size": [dst_w, dst_h],
        "source_meta": meta,
        "scenes": plan_scenes,
    }


def _scene_filter(sc: dict, idx: int, dst_w: int, dst_h: int, fps: int, single: bool) -> str:
    m = sc["mode"]
    in_lbl = "[0:v]" if single else f"[sv{idx}]"
    out_lbl = "[v]" if single else f"[ov{idx}]"
    pre = "" if single else f"[0:v]trim=start={sc['start']:.3f}:end={sc['end']:.3f},setpts=PTS-STARTPTS,fps={fps}[sv{idx}];"
    fps_prefix = f"fps={fps}," if single else ""

    if m == "letterbox":
        body = f"{in_lbl}{fps_prefix}scale={dst_w}:{dst_h}:force_original_aspect_ratio=decrease,pad={dst_w}:{dst_h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1{out_lbl}"
    elif m == "center_crop" or m == "track":
        cw, ch, cx, cy = sc["crop_w"], sc["crop_h"], sc["crop_x"], sc["crop_y"]
        body = f"{in_lbl}{fps_prefix}crop={cw}:{ch}:{cx}:{cy},scale={dst_w}:{dst_h},setsar=1{out_lbl}"
    elif m == "split_dual":
        top_h = (dst_h // 2) & ~1
        bot_h = dst_h - top_h
        body = (
            f"{in_lbl}{fps_prefix}split=2[sl{idx}][sr{idx}];"
            f"[sl{idx}]crop=iw/2:ih:0:0,scale={dst_w}:{top_h}:force_original_aspect_ratio=increase,crop={dst_w}:{top_h}[top{idx}];"
            f"[sr{idx}]crop=iw/2:ih:iw/2:0,scale={dst_w}:{bot_h}:force_original_aspect_ratio=increase,crop={dst_w}:{bot_h}[bot{idx}];"
            f"[top{idx}][bot{idx}]vstack=inputs=2,setsar=1{out_lbl}"
        )
    else:  # blur_pad
        body = (
            f"{in_lbl}{fps_prefix}split=2[bg{idx}][fg{idx}];"
            f"[bg{idx}]scale={dst_w}:{dst_h}:force_original_aspect_ratio=increase,crop={dst_w}:{dst_h},boxblur=24:4[b{idx}];"
            f"[fg{idx}]scale={dst_w}:{dst_h}:force_original_aspect_ratio=decrease[f{idx}];"
            f"[b{idx}][f{idx}]overlay=(W-w)/2:(H-h)/2,setsar=1{out_lbl}"
        )
    return pre + body


def render_from_plan(ffmpeg_bin: str, video: Path, output: Path, plan: dict, encoder: str, fps: int) -> None:
    dst_w, dst_h = plan["target_size"]
    scenes = plan.get("scenes") or []
    if not scenes:
        raise RuntimeError("Plan icinde islenecek sahne bulunamadi (`scenes` bos).")
    has_audio = bool(plan["source_meta"].get("has_audio"))
    output.parent.mkdir(parents=True, exist_ok=True)

    single = len(scenes) == 1 or all(
        (s["mode"], s["crop_x"], s["crop_y"], s["crop_w"], s["crop_h"])
        == (scenes[0]["mode"], scenes[0]["crop_x"], scenes[0]["crop_y"], scenes[0]["crop_w"], scenes[0]["crop_h"])
        for s in scenes
    )
    if single:
        fc = _scene_filter(scenes[0], 0, dst_w, dst_h, fps, single=True)
        maps = ["-map", "[v]"]
        if has_audio:
            maps.extend(["-map", "0:a?"])
    else:
        parts = [_scene_filter(sc, i, dst_w, dst_h, fps, single=False) for i, sc in enumerate(scenes)]
        if has_audio:
            for i, sc in enumerate(scenes):
                dur = sc["end"] - sc["start"]
                if dur > 0.04:
                    out_st = max(0.0, dur - 0.012)
                    parts.append(f"[0:a]atrim=start={sc['start']:.3f}:end={sc['end']:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.012,afade=t=out:st={out_st:.4f}:d=0.012[oa{i}]")
                else:
                    parts.append(f"[0:a]atrim=start={sc['start']:.3f}:end={sc['end']:.3f},asetpts=PTS-STARTPTS[oa{i}]")
            parts.append("".join(f"[ov{i}][oa{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=1:a=1[v][a]")
            maps = ["-map", "[v]", "-map", "[a]"]
        else:
            parts.append("".join(f"[ov{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=1:a=0[v]")
            maps = ["-map", "[v]"]
        fc = ";".join(parts)

    enc_args = ["-c:v", encoder, "-pix_fmt", "yuv420p"]
    if encoder == "libx264":
        enc_args.extend(["-preset", "medium", "-crf", "18"])
    aud_args = ["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]

    cmd = [ffmpeg_bin, "-y", "-v", "error", "-i", str(video), "-filter_complex", fc, *maps, *enc_args, *aud_args, str(output)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"ffmpeg reframe failed ({res.returncode})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Reframe horizontal video to 9:16 / 4:5 / 1:1")
    parser.add_argument("input", type=Path, help="Input video file")
    parser.add_argument("output", nargs="?", type=Path, default=None, help="Output MP4 path")
    parser.add_argument("--ratio", choices=["9:16", "4:5", "1:1"], default="9:16")
    parser.add_argument("--mode", choices=["auto", "blur_pad", "letterbox", "center_crop", "split_dual", "track"], default="auto")
    parser.add_argument("--plan-only", type=Path, default=None, help="Write scene framing plan JSON and exit without rendering")
    parser.add_argument("--plan", type=Path, default=None, help="Render from an existing framing plan JSON")
    parser.add_argument("--encoder", choices=["auto", "libx264", "h264_nvenc", "h264_qsv", "h264_amf", "h264_videotoolbox"], default="auto")
    parser.add_argument("--fps", type=int, default=30, help="Target CFR frame rate (default: 30)")
    parser.add_argument("--json", action="store_true", help="Print JSON result")
    args = parser.parse_args()

    if args.fps <= 0:
        print("HATA: --fps 0'dan buyuk olmali.", file=sys.stderr)
        return 2
    if not args.input.is_file():
        print(f"HATA: Girdi bulunamadi: {args.input}", file=sys.stderr)
        return 2

    ffmpeg_bin = _require_bin("ffmpeg")
    ffprobe_bin = _require_bin("ffprobe")

    try:
        if args.plan is not None:
            plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        else:
            meta = probe_video(ffprobe_bin, args.input)
            plan = build_plan(ffmpeg_bin, args.input, meta, args.ratio, args.mode)

        if args.plan_only is not None:
            args.plan_only.parent.mkdir(parents=True, exist_ok=True)
            args.plan_only.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if args.json:
                print(json.dumps({"status": "planned", "plan_file": str(args.plan_only), "plan": plan}, ensure_ascii=False, indent=2))
            else:
                print(f"Plan yazildi ({len(plan['scenes'])} sahne): {args.plan_only}")
            return 0

        out_path = args.output or args.input.with_name(f"{args.input.stem}_{args.ratio.replace(':', 'x')}.mp4")
        enc = pick_encoder(ffmpeg_bin, args.encoder)
        render_from_plan(ffmpeg_bin, args.input, out_path, plan, enc, args.fps)

        result = {
            "status": "rendered",
            "output": str(out_path),
            "ratio": plan["ratio"],
            "target_size": plan["target_size"],
            "encoder": enc,
            "fps": args.fps,
            "scene_count": len(plan["scenes"]),
        }
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"Reframe tamam: {out_path} ({plan['target_size'][0]}x{plan['target_size'][1]}, enc={enc})")
        return 0
    except RuntimeError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
