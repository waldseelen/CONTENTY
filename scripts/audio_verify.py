#!/usr/bin/env python3
"""audio_verify.py — Pre-render audio loudness & Whisper ASR round-trip pronunciation gate.

Measures EBU R128 loudness + true peak on voice/media files and optionally verifies
spoken transcription against expected script text via faster-whisper WER diff.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from qc_checks import QCError, require_bin, run_ebur128


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s']", " ", text.lower())
    return [w for w in cleaned.split() if w]


def _word_error_rate(ref: list[str], hyp: list[str]) -> tuple[float, list[str]]:
    if not ref:
        return (0.0 if not hyp else 1.0), []
    n, m = len(ref), len(hyp)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    ref_set, hyp_set = set(ref), set(hyp)
    mismatches = sorted(ref_set - hyp_set)[:12]
    return round(dp[n][m] / n, 4), mismatches


def _load_script_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig").strip()
    if path.suffix.lower() != ".json":
        return raw
    data = json.loads(raw)
    if isinstance(data, dict) and isinstance(data.get("segments"), list):
        return " ".join(str(s.get("text") or "") for s in data["segments"] if isinstance(s, dict))
    if isinstance(data, list):
        return " ".join(str(s.get("text") if isinstance(s, dict) else s) for s in data)
    return str(data.get("text") or "") if isinstance(data, dict) else raw


def _parse_lufs_range(raw: str) -> tuple[float, float]:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise QCError("INVALID_LUFS_RANGE", f"Invalid --lufs-range '{raw}'; expected 'min,max'")
    lo, hi = float(parts[0]), float(parts[1])
    return (hi, lo) if lo > hi else (lo, hi)


def _load_whisper_model(model_size: str):
    if importlib.util.find_spec("faster_whisper") is None:
        raise QCError("MISSING_ASR_DEP", "faster-whisper not installed; pass --skip-asr or install faster-whisper.")
    from faster_whisper import WhisperModel  # type: ignore

    return WhisperModel(model_size, device="auto", compute_type="int8")


def _transcribe_with_model(model, audio_path: Path, lang: str) -> str:
    segs, _ = model.transcribe(str(audio_path), language=lang, vad_filter=True)
    return " ".join(s.text.strip() for s in segs if s.text)


def _collect_targets(args: argparse.Namespace) -> tuple[list[Path], str]:
    if args.audio is not None:
        p = args.audio.resolve()
        if not p.is_file():
            raise QCError("FILE_NOT_FOUND", f"Audio file not found: {p}")
        script = _load_script_text(args.script.resolve()) if args.script else ""
        return [p], script
    mpath = args.manifest.resolve()
    if not mpath.is_file():
        raise QCError("MANIFEST_NOT_FOUND", f"TTS manifest not found: {mpath}")
    mdata = json.loads(mpath.read_text(encoding="utf-8-sig"))
    files = [mpath.parent / str(seg["file"]) for seg in mdata.get("segments", []) if seg.get("file")]
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        raise QCError("SEGMENT_FILE_MISSING", f"Missing audio segment(s): {missing[:3]}")
    if not files:
        raise QCError("EMPTY_MANIFEST", "Manifest contains zero segments.")
    script = _load_script_text(args.script.resolve()) if args.script else " ".join(
        str(seg.get("text") or "") for seg in mdata.get("segments", [])
    )
    return files, script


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
    parser = argparse.ArgumentParser(description="CONTENTY Pre-Render Audio & Pronunciation Gate")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--audio", type=Path, help="Single WAV/MP3/MP4 media file")
    src.add_argument("--manifest", type=Path, help="TTS manifest.json path")
    parser.add_argument("--script", type=Path, default=None, help="Expected script (.txt or .json)")
    parser.add_argument("--channel", type=Path, default=None, help="Locked channel.json contract")
    parser.add_argument("--lufs-range", default=None, help="Allowed LUFS range min,max (e.g. -16,-14)")
    parser.add_argument("--max-tp", type=float, default=None, help="Max true peak dBTP (default -1.0)")
    parser.add_argument("--max-wer", type=float, default=0.08, help="Max allowed Whisper WER (default 0.08)")
    parser.add_argument("--whisper-model", default="base", help="faster-whisper model size (default: base)")
    parser.add_argument("--skip-asr", action="store_true", help="Skip Whisper ASR round-trip check")
    parser.add_argument("--out-report", type=Path, default=None, help="Write JSON report to path")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(_normalize_argv(sys.argv[1:]))

    try:
        ch_data: dict = {}
        if args.channel is not None:
            ch_path = args.channel.resolve()
            if not ch_path.is_file():
                raise QCError("CHANNEL_NOT_FOUND", f"Channel config not found: {ch_path}")
            ch_data = json.loads(ch_path.read_text(encoding="utf-8-sig"))
        ch_audio = ch_data.get("audio") or {}
        lang = str(ch_data.get("lang") or "en")

        if args.lufs_range:
            lufs_min, lufs_max = _parse_lufs_range(args.lufs_range)
        elif "lufs_min" in ch_audio and "lufs_max" in ch_audio:
            lufs_min, lufs_max = float(ch_audio["lufs_min"]), float(ch_audio["lufs_max"])
        else:
            lufs_min, lufs_max = -16.0, -14.0
        max_tp = args.max_tp if args.max_tp is not None else float(ch_audio.get("true_peak_max", -1.0))

        ffmpeg_bin = require_bin("ffmpeg")
        targets, expected_script = _collect_targets(args)
        run_asr = (not args.skip_asr) and bool(expected_script.strip())
        whisper_model = _load_whisper_model(args.whisper_model) if run_asr else None
        failures: list[str] = []
        loudness_rows: list[dict] = []
        asr_texts: list[str] = []

        for fpath in targets:
            rep = run_ebur128(ffmpeg_bin, fpath, target_lufs=(lufs_min + lufs_max) / 2.0, max_tp=max_tp)
            loudness_rows.append({"file": fpath.name, **asdict(rep)})
            if not (lufs_min <= rep.integrated_lufs <= lufs_max):
                failures.append(f"[LUFS_OUT_OF_RANGE] {fpath.name}: {rep.integrated_lufs:.1f} LUFS not in [{lufs_min:.1f}, {lufs_max:.1f}]")
            if rep.true_peak_dbtp > max_tp:
                failures.append(f"[TRUE_PEAK_EXCEEDED] {fpath.name}: {rep.true_peak_dbtp:.2f} dBTP > {max_tp:.1f}")
            if whisper_model is not None:
                asr_texts.append(_transcribe_with_model(whisper_model, fpath, lang))

        wer: float | None = None
        mismatches: list[str] = []
        if whisper_model is not None:
            ref_words = _norm_words(expected_script)
            hyp_words = _norm_words(" ".join(asr_texts))
            wer, mismatches = _word_error_rate(ref_words, hyp_words)
            if wer > args.max_wer:
                failures.append(f"[ASR_WER_HIGH] WER={wer:.3f} > max={args.max_wer:.3f}; missing={mismatches[:6]}")

        passed = len(failures) == 0
        primary_path = args.audio.resolve() if args.audio else args.manifest.resolve()
        payload = {
            "passed": passed,
            "input": str(primary_path),
            "input_sha256": _sha256_file(primary_path),
            "lufs_range": [lufs_min, lufs_max],
            "max_true_peak_dbtp": max_tp,
            "loudness": loudness_rows,
            "asr_skipped": args.skip_asr,
            "wer": wer,
            "mismatches": mismatches,
            "failures": failures,
        }
        if args.out_report is not None:
            args.out_report.parent.mkdir(parents=True, exist_ok=True)
            args.out_report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"[AUDIO VERIFY {'PASS' if passed else 'FAIL'}] {primary_path.name} (WER={wer})")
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
