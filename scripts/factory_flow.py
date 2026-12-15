#!/usr/bin/env python3
"""factory_flow.py — Stage runners for `factory.py` (one function per gate).

Each runner executes the real work for a stage and returns `(artifact, metrics)`;
the artifact is what `stage_gate.py` hashes into the receipt. A runner raises
`StageError` instead of returning a failed result, so a stage is never recorded
as passed by accident.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from finalize import normalize, resolve_target
from factory_strategy import check_strategy, make_thumbnail
from qc_checks import QCError, require_bin
from stage_gate import sha256_file
from studio import secret_path

FACTORY_TEMPLATES = SCRIPTS.parent / "templates" / "factory"
FLOWS: dict[str, tuple[str, ...]] = {
    source: tuple(spec["stages"])
    for source, spec in json.loads((FACTORY_TEMPLATES / "flows.json").read_text(encoding="utf-8-sig"))["sources"].items()
}
APPROVED_KEY = "approved_artifacts_sha256"
RAW_VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".webm")
TITLE_RE = re.compile(r"\*\*Title:\*\*[ \t]*([^\r\n]+)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


class StageError(RuntimeError):
    """A stage could not pass. `code` is machine-readable; `message` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Job:
    dir: Path
    channel_path: Path
    channel: dict
    fmt: str
    targets: tuple[str, ...] = ("youtube:long",)
    flow: tuple[str, ...] = ()

    @property
    def exports(self) -> Path:
        return self.dir / "05-exports"


def run_tool(script: str, *args: object) -> str:
    """Run a sibling script; return stdout or raise StageError with the tool's own message."""
    runner = [shutil.which("node") or "node"] if script.endswith(".mjs") else [sys.executable]
    res = subprocess.run(
        [*runner, str(SCRIPTS / script), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if res.returncode != 0:
        detail = (res.stderr.strip() or res.stdout.strip())[-600:]
        raise StageError(f"{Path(script).stem.upper().replace('-', '_')}_FAILED", detail)
    return res.stdout


def _write_report(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _load_list(path: Path, keys: tuple[str, ...], label: str) -> list:
    if not path.is_file():
        raise StageError("INPUT_MISSING", f"{label} not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        return data
    for key in keys:
        if isinstance(data.get(key), list):
            return data[key]
    raise StageError("INPUT_INVALID", f"{label} must be a list or contain one of {keys}: {path}")


def _require_title(job: Job) -> str:
    meta = job.dir / "07-publish" / "youtube" / "metadata.md"
    text = COMMENT_RE.sub("", meta.read_text(encoding="utf-8-sig")) if meta.is_file() else ""
    match = TITLE_RE.search(text)
    title = match.group(1).strip() if match else ""
    if not title:
        raise StageError("TITLE_MISSING", f"Write the video title in {meta} (`- **Title:** ...`) before running gates.")
    return title


def _raw_video(job: Job) -> Path:
    raws = sorted(p for p in (job.dir / "01-raw").iterdir() if p.suffix.lower() in RAW_VIDEO_EXTS)
    if len(raws) != 1:
        raise StageError("RAW_VIDEO_AMBIGUOUS", f"01-raw/ must hold exactly one source video, found {len(raws)}.")
    return raws[0]


def stage_strategy_ok(job: Job) -> tuple[Path, dict]:
    try:
        metrics = check_strategy(job.dir, str(job.channel.get("lang") or "en"), lambda *a: run_tool(*a))
    except ValueError as exc:
        code, _, message = str(exc).partition(": ")
        raise StageError(code, message) from exc
    return _write_report(job.exports / "strategy_ok.json", {"passed": True, **metrics}), metrics


def stage_data_ok(job: Job) -> tuple[Path, dict]:
    metrics: dict = {"title": _require_title(job)}
    if job.fmt in ("recorded", "live"):
        metrics["source"] = _raw_video(job).name
    else:
        segs = _load_list(job.dir / "06-metadata" / "narration.json", ("segments",), "narration.json")
        slides = _load_list(job.dir / "03-graphics" / "slides.json", ("slides", "cards"), "slides.json")
        if not segs or len(segs) != len(slides):
            raise StageError("SLIDE_SEGMENT_MISMATCH", f"{len(slides)} slides vs {len(segs)} narration segments; they must be 1:1.")
        metrics["segments"] = len(segs)
        questions = job.dir / "00-source" / "questions.json"
        if questions.is_file():
            run_tool("fact_check.py", "--input", questions, "--channel", job.channel_path,
                     "--out-report", job.exports / "fact_check.json", "--json")
            metrics["fact_checked"] = True
    return _write_report(job.exports / "data_ok.json", {"passed": True, **metrics}), metrics


def stage_audio_ok(job: Job) -> tuple[Path, dict]:
    raw_dir, out_dir = job.dir / "04-audio" / "tts-raw", job.dir / "04-audio" / "tts"
    narration = job.dir / "06-metadata" / "narration.json"
    run_tool("tts_local.py", narration, "--channel", job.channel_path, "--outdir", raw_dir, "--json")
    manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    target, max_tp = resolve_target(job.channel_path, None)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        ffmpeg_bin = require_bin("ffmpeg")
        for seg in manifest["segments"]:
            wav_name = Path(seg["file"]).with_suffix(".wav").name
            normalize(ffmpeg_bin, raw_dir / seg["file"], out_dir / wav_name, target, max_tp)
            seg["file"] = wav_name
    except QCError as exc:
        raise StageError(exc.code, exc.message) from exc
    _write_report(out_dir / "manifest.json", manifest)

    report = job.exports / "audio_ok.json"
    verify_args: list[object] = ["--manifest", out_dir / "manifest.json", "--channel", job.channel_path, "--out-report", report, "--json"]
    asr = importlib.util.find_spec("faster_whisper") is not None and os.environ.get("CONTENTY_SKIP_ASR") != "1"
    if not asr:
        verify_args.append("--skip-asr")
    run_tool("audio_verify.py", *verify_args)
    return report, {"segments": len(manifest["segments"]), "duration": manifest["duration"], "asr_checked": asr}


def _slide_format(job: Job) -> str:
    video = job.channel.get("video") or {}
    return "video-9x16" if int(video.get("height", 1080)) > int(video.get("width", 1920)) else "video-16x9"


def stage_sample_ok(job: Job) -> tuple[Path, dict]:
    out = job.dir / "03-graphics" / "canary"
    run_tool("render_carousel.mjs", job.dir / "03-graphics" / "slides.json", "--format", _slide_format(job), "--canary", 2, "--out", out, "--json")
    return out / "render_report.json", {"format": _slide_format(job)}


def stage_rendered(job: Job) -> tuple[Path, dict]:
    final = job.exports / "final.mp4"
    if job.fmt in ("recorded", "live"):
        edit = job.dir / "02-cut" / "edit.mp4"  # a hand-made cut replaces the automatic silence pass
        clean = job.dir / "02-cut" / "clean.mp4"
        if not edit.is_file():
            run_tool("remove-silence.py", _raw_video(job), clean)
        run_tool("finalize.py", edit if edit.is_file() else clean, final, "--channel", job.channel_path)
        return final, {"source": _raw_video(job).name, "manual_edit": edit.is_file()}
    frames = job.dir / "03-graphics" / "frames"
    if frames.is_dir():
        shutil.rmtree(frames)  # stale frames would break the 1:1 frame/segment contract
    run_tool("render_carousel.mjs", job.dir / "03-graphics" / "slides.json", "--format", _slide_format(job), "--out", frames, "--json")
    args: list[object] = ["--frames", frames, "--manifest", job.dir / "04-audio" / "tts" / "manifest.json",
                          "--out", final, "--channel", job.channel_path, "--json"]
    music = next((p for p in sorted((job.dir / "04-audio").glob("music.*")) if p.is_file()), None)
    if music is not None:
        args += ["--music", music]
    info = json.loads(run_tool("assemble.py", *args))
    return final, {"slides": info["slides"], "duration": info["duration"], "music": bool(music)}


def stage_qc_passed(job: Job) -> tuple[Path, dict]:
    report = job.exports / "qc_video.json"
    qc_args: list[object] = [job.exports / "final.mp4", "--channel", job.channel_path,
                             "--contact-sheet", job.exports / "qc_3x2.jpg", "--out-report", report, "--json"]
    if job.fmt == "faceless":
        qc_args.append("--skip-visual-scan")  # held slides are frozen/dark by design; canary covers slide visuals
    run_tool("qc_gate.py", *qc_args)
    thumbnail = make_thumbnail(job.dir, job.channel_path, job.exports / "final.mp4", lambda *a: run_tool(*a))
    run_tool("build_publish_pack.py", job.dir)
    run_tool("social_qc.py", job.dir, "--out-report", job.exports / "qc_social.json", "--json")
    run_tool("build_publish_pack.py", job.dir)
    summary = load_manifest(job.dir)["qc_summary"]
    if summary.get("all_gates_passed") is not True:
        raise StageError("GATES_NOT_PASSED", f"publish-manifest still reports missing/failed gates: {summary.get('missing_reports')}")
    return report, {"all_gates_passed": True, "thumbnail": thumbnail}


def stage_uploaded_private(job: Job) -> tuple[Path, dict]:
    run_tool("stage_gate.py", "verify", "--job-dir", job.dir, "--stage", "qc_passed", "--channel", job.channel_path)
    summary = load_manifest(job.dir)["qc_summary"]
    if summary.get("director_approved") is not True:
        raise StageError("NOT_APPROVED", "Director approval missing. The human runs `factory.py approve <job>` after watching the video.")
    artifacts = job.dir / "07-publish" / "artifacts.json"
    if not artifacts.is_file() or sha256_file(artifacts) != summary.get(APPROVED_KEY):
        raise StageError("APPROVAL_STALE", "07-publish/artifacts.json changed after approval (or was never approved). Re-run `targets_ok` and approve again.")
    report, attempt = job.exports / "upload.json", job.exports / "upload_attempt.json"
    if attempt.is_file() and not report.is_file():
        raise StageError("UPLOAD_OUTCOME_UNKNOWN", "A previous upload attempt may have reached YouTube. Check YouTube Studio, then delete "
                         f"{attempt} to retry. The factory never retries on its own.")
    yt = job.channel.get("youtube") or {}
    secrets = [secret_path(Path(str(yt.get("token_path") or ".secrets/youtube_token.json"))), secret_path(Path(".secrets/client_secret.json"))]
    if importlib.util.find_spec("googleapiclient") is None or not any(p.is_file() for p in secrets):
        raise StageError("UPLOAD_NOT_CONFIGURED", "YouTube upload is not set up (Google API packages or OAuth files missing). Follow docs/OAUTH_KURULUM.md; nothing was sent.")
    _write_report(attempt, {"started_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
    out = run_tool("publish_adapter.py", job.dir, "--adapter", "youtube", "--channel", job.channel_path, "--execute", "--json")
    report.write_text(out, encoding="utf-8")
    return report, {"privacy": "private"}


def load_manifest(job_dir: Path) -> dict:
    return json.loads((job_dir / "07-publish" / "publish-manifest.json").read_text(encoding="utf-8-sig"))


RUNNERS = {
    "strategy_ok": stage_strategy_ok,
    "data_ok": stage_data_ok,
    "audio_ok": stage_audio_ok,
    "sample_ok": stage_sample_ok,
    "rendered": stage_rendered,
    "qc_passed": stage_qc_passed,
    "uploaded_private": stage_uploaded_private,
}
