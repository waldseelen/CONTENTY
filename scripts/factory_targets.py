#!/usr/bin/env python3
"""factory_targets.py — Targets, clips and the `targets_ok` / `live_ready` stages (SPEC section 9).

`platforms.json` and `00-source/clips.json` are parsed once, here, into typed
records; the stage code below only sees those records. Stage runners raise
`StageError` with a machine-readable code, never a bare string.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from factory_flow import FACTORY_TEMPLATES, FLOWS, Job, StageError, run_tool, _write_report
from qc_checks import QCError, require_bin
from stage_gate import sha256_file

DEFAULT_TARGETS = ("youtube:long",)
CLIP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")
EXTRA_FORMATS = ("short", "clip")
ARTIFACTS_REL = "07-publish/artifacts.json"
THUMBNAIL_REL = "07-publish/youtube/thumbnail.png"
METADATA_REL = "07-publish/youtube/metadata.md"


@dataclass(frozen=True)
class Target:
    id: str
    platform: str
    format: str
    aspect: str
    width: int | None
    height: int | None
    max_seconds: float | None
    title_max: int | None
    caption_max: int | None


@dataclass(frozen=True)
class Clip:
    id: str
    start: float
    end: float
    targets: tuple[str, ...]
    title: str
    caption: str
    why: str


@functools.lru_cache(maxsize=1)
def load_platforms() -> dict[str, Target]:
    path = FACTORY_TEMPLATES / "platforms.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))["targets"]
        return {tid: Target(tid, **{k: spec[k] for k in ("platform", "format", "aspect", "width", "height", "max_seconds", "title_max", "caption_max")})
                for tid, spec in raw.items()}
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise StageError("PLATFORMS_INVALID", f"{path} is unreadable or malformed: {exc}") from exc


def resolve_targets(state: dict) -> tuple[str, ...]:
    """The job's targets; jobs opened before SPEC 9 carry none and default to the YouTube long video."""
    if "targets" not in state:
        return DEFAULT_TARGETS
    raw = state["targets"]
    if not (isinstance(raw, list) and raw and all(isinstance(t, str) for t in raw)):
        raise StageError("STATE_INVALID", "state.json `targets` must be a non-empty list of target ids.")
    return tuple(raw)


def resolve_flow(state: dict) -> tuple[str, ...]:
    """The job's own stage order; jobs opened before SPEC 9 carry none and use the source's default."""
    if "flow" not in state:
        return FLOWS.get(str(state.get("format") or "faceless"), ())
    raw = state["flow"]
    if not (isinstance(raw, list) and raw and all(isinstance(s, str) for s in raw)):
        raise StageError("STATE_INVALID", "state.json `flow` must be a non-empty list of stage names.")
    return tuple(raw)


def _orientation(width: int, height: int) -> str:
    return "vertical" if height > width else "horizontal"


def validate_targets(requested: list[str], fmt: str, channel: dict) -> tuple[str, ...]:
    """Check `--target` values at `new` (SPEC 9 rules); return them de-duplicated, master first."""
    platforms = load_platforms()
    ids = tuple(dict.fromkeys(requested))
    unknown = [t for t in ids if t not in platforms]
    if unknown:
        raise StageError("TARGET_UNKNOWN", f"Unknown target(s) {unknown}; known: {sorted(platforms)}")
    master, extras = platforms[ids[0]], [platforms[t] for t in ids[1:]]
    if master.format == "clip" or master.width is None or master.height is None:
        raise StageError("TARGET_MASTER_INVALID", f"{master.id} cannot be the master: a clip is cut from a master, it is not one.")
    if (fmt == "live") != (master.id == "youtube:live"):
        raise StageError("TARGET_MASTER_INVALID", "A live source needs the master youtube:live, and youtube:live is valid only for a live source.")
    video = channel["video"]
    if _orientation(master.width, master.height) != _orientation(int(video["width"]), int(video["height"])):
        raise StageError("TARGET_ASPECT_MISMATCH", f"{master.id} is {master.aspect} but the channel lock renders {video['width']}x{video['height']}.")
    bad = [t.id for t in extras if t.format not in EXTRA_FORMATS]
    if bad:
        raise StageError("TARGET_EXTRA_INVALID", f"Extra targets must have format short or clip; got {bad}.")
    return ids


def _num(value: object, field: str, clip_id: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StageError("CLIPS_INVALID", f"clip '{clip_id}': `{field}` must be a number.")
    return float(value)


def _text(raw: dict, field: str, clip_id: str, required: bool) -> str:
    value = raw.get(field, "")
    if not isinstance(value, str):
        raise StageError("CLIPS_INVALID", f"clip '{clip_id}': `{field}` must be a string.")
    if required and not value.strip():
        raise StageError("CLIPS_INVALID", f"clip '{clip_id}': `{field}` is required.")
    return value.strip()


def parse_clips(path: Path, extras: tuple[Target, ...]) -> tuple[Clip, ...]:
    """Parse 00-source/clips.json (SPEC 9.1) into Clips; every extra target must get at least one."""
    if not path.is_file():
        raise StageError("CLIPS_MISSING", f"{path} not found. This job has extra targets {[t.id for t in extras]}; write the clips first (SPEC 9.1).")
    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))["clips"]
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise TypeError("`clips` must be a list of objects")
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise StageError("CLIPS_INVALID", f"{path.name} must be {{\"clips\": [...]}}: {exc}") from exc
    by_id = {t.id: t for t in extras}
    clips: list[Clip] = []
    for raw in entries:
        cid = raw.get("id")
        if not isinstance(cid, str) or not CLIP_ID_RE.match(cid) or any(c.id == cid for c in clips):
            raise StageError("CLIP_ID_INVALID", f"Clip id {cid!r} must match {CLIP_ID_RE.pattern} and be unique.")
        start, end = _num(raw.get("start"), "start", cid), _num(raw.get("end"), "end", cid)
        if start < 0 or start >= end:
            raise StageError("CLIP_RANGE_INVALID", f"clip '{cid}': start {start} must be >= 0 and less than end {end}.")
        tids = raw.get("targets")
        if not (isinstance(tids, list) and tids and all(isinstance(t, str) for t in tids)):
            raise StageError("CLIPS_INVALID", f"clip '{cid}': `targets` must be a non-empty list of target ids.")
        outside = [t for t in tids if t not in by_id]
        if outside:
            raise StageError("CLIP_TARGET_INVALID", f"clip '{cid}': {outside} are not extra targets of this job ({sorted(by_id)}).")
        clip = Clip(cid, start, end, tuple(dict.fromkeys(tids)), _text(raw, "title", cid, False),
                    _text(raw, "caption", cid, True), _text(raw, "why", cid, True))
        for tid in clip.targets:
            _check_limits(clip, by_id[tid])
        clips.append(clip)
    uncovered = [t.id for t in extras if not any(t.id in c.targets for c in clips)]
    if uncovered:
        raise StageError("CLIPS_MISSING", f"No clip is assigned to target(s) {uncovered} in {path.name}.")
    return tuple(clips)


def _check_limits(clip: Clip, target: Target) -> None:
    if target.max_seconds is not None and clip.end - clip.start > target.max_seconds:
        raise StageError("CLIP_TOO_LONG", f"clip '{clip.id}' runs {clip.end - clip.start:.1f}s; {target.id} allows {target.max_seconds:g}s.")
    if target.title_max is not None and not clip.title:
        raise StageError("CLIPS_INVALID", f"clip '{clip.id}': `title` is required for {target.id}.")
    if target.title_max is not None and len(clip.title) > target.title_max:
        raise StageError("CLIP_TEXT_TOO_LONG", f"clip '{clip.id}': title has {len(clip.title)} characters; {target.id} allows {target.title_max}.")
    if target.caption_max is not None and len(clip.caption) > target.caption_max:
        raise StageError("CLIP_TEXT_TOO_LONG", f"clip '{clip.id}': caption has {len(clip.caption)} characters; {target.id} allows {target.caption_max}.")


def _probe(path: Path) -> tuple[int, int, float | None]:
    """(width, height, duration seconds or None for an image) via ffprobe."""
    try:
        res = subprocess.run([require_bin("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height:format=duration", "-of", "json", str(path)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    except QCError as exc:
        raise StageError(exc.code, exc.message) from exc
    try:
        data = json.loads(res.stdout)
        stream, duration = data["streams"][0], data.get("format", {}).get("duration")
        return int(stream["width"]), int(stream["height"]), (float(duration) if duration is not None else None)
    except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
        raise StageError("PROBE_FAILED", f"ffprobe could not read {path.name}: {res.stderr.strip()[-200:]}") from exc


def _entry(job: Job, art_id: str, role: str, target: str, kind: str, path: Path) -> dict:
    entry: dict = {"id": art_id, "role": role, "target": target, "kind": kind, "path": path.relative_to(job.dir).as_posix(),
                   "sha256": sha256_file(path), "bytes": path.stat().st_size}
    if kind != "text":
        width, height, duration = _probe(path)
        entry.update(width=width, height=height)
        if duration is not None:
            entry["duration_s"] = round(duration, 3)
    return entry


def _master_video(job: Job) -> Path:
    """build_publish_pack.py copies 05-exports/final.mp4 into 07-publish/youtube/; fall back to the export if it has not run."""
    for path in (job.dir / "07-publish" / "youtube" / "final.mp4", job.exports / "final.mp4"):
        if path.is_file():
            return path
    raise StageError("MASTER_MISSING", "No master video: 05-exports/final.mp4 does not exist. Run the rendered stage first.")


def _render_clip(job: Job, clip: Clip, target: Target, master: Path, master_size: tuple[int, int]) -> Path:
    cut_dir = job.dir / "02-cut"
    stem = f"{target.platform}-{clip.id}-{target.format}"
    cut, vert = cut_dir / f"{stem}-cut.mp4", cut_dir / f"{stem}-vert.mp4"
    out = job.dir / "07-publish" / target.platform / f"{clip.id}-{target.format}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    cut_args: list[object] = [master, cut, "--start", clip.start, "--end", clip.end]
    words = next(iter(sorted(cut_dir.glob("*_timed.json"))), None)
    if words is not None:
        cut_args += ["--words", words]
    run_tool("cut_segment.py", *cut_args)
    reframe = target.aspect == "9:16" and _orientation(*master_size) == "horizontal"
    if reframe:
        run_tool("reframe_vertical.py", cut, vert, "--ratio", "9:16", "--mode", "blur_pad")
    vertical = target.aspect == "9:16"
    profile: list[object] = ["--profile", "shorts"] if vertical else ["--channel", job.channel_path]
    run_tool("finalize.py", vert if reframe else cut, out, *profile)
    qc_args: list[object] = [out, *profile, "--out-report", job.exports / f"{stem}.report.json"]
    if job.fmt == "faceless":
        qc_args.append("--skip-visual-scan")  # same reason as the master: held slides are frozen by design
    run_tool("qc_gate.py", *qc_args)
    return out


def _verify_output(out: Path, clip: Clip, target: Target, master_size: tuple[int, int]) -> None:
    width, height, duration = _probe(out)
    want = (target.width, target.height) if target.aspect != "source" else master_size
    if (width, height) != want:
        raise StageError("TARGET_SIZE_MISMATCH", f"{out.name} is {width}x{height}; {target.id} needs {want[0]}x{want[1]}.")
    if target.max_seconds is not None and duration is not None and duration > target.max_seconds:
        raise StageError("CLIP_TOO_LONG", f"{out.name} runs {duration:.1f}s after snapping; {target.id} allows {target.max_seconds:g}s. Shorten clip '{clip.id}'.")


def stage_targets_ok(job: Job) -> tuple[Path, dict]:
    platforms = load_platforms()
    master_target = job.targets[0]
    master = _master_video(job)
    thumb, meta = job.dir / THUMBNAIL_REL, job.dir / METADATA_REL
    for needed in (thumb, meta):
        if not needed.is_file():
            raise StageError("MASTER_ARTIFACT_MISSING", f"{needed.relative_to(job.dir).as_posix()} is missing; the qc_passed stage makes it.")
    artifacts = [_entry(job, "master-video", "master", master_target, "video", master),
                 _entry(job, "master-thumbnail", "master", master_target, "image", thumb),
                 _entry(job, "master-metadata", "master", master_target, "text", meta)]
    master_w, master_h, master_s = artifacts[0]["width"], artifacts[0]["height"], artifacts[0]["duration_s"]
    extras = tuple(platforms[t] for t in job.targets[1:])
    clips = parse_clips(job.dir / "00-source" / "clips.json", extras) if extras else ()
    for clip in clips:
        if clip.end > master_s:
            raise StageError("CLIP_OUT_OF_RANGE", f"clip '{clip.id}' ends at {clip.end}s but the master runs {master_s}s.")
    for clip in clips:
        for tid in clip.targets:
            target = platforms[tid]
            out = _render_clip(job, clip, target, master, (master_w, master_h))
            _verify_output(out, clip, target, (master_w, master_h))
            artifacts.append({**_entry(job, f"{clip.id}-{target.platform}-{target.format}", "clip", tid, "video", out),
                              "clip_id": clip.id, "start": clip.start, "end": clip.end,
                              "title": clip.title, "caption": clip.caption, "why": clip.why})
    report = _write_report(job.dir / ARTIFACTS_REL, {
        "schema_version": "1.0.0", "job_id": job.dir.name,
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "artifacts": artifacts})
    return report, {"targets": list(job.targets), "clips": len(clips), "artifacts": len(artifacts)}


def stage_live_ready(job: Job) -> tuple[Path, dict]:
    strategy = json.loads((job.dir / "00-source" / "strategy.json").read_text(encoding="utf-8-sig"))
    youtube = job.dir / "07-publish" / "youtube"
    pack = youtube / "live-pack.md"
    pack.write_text(f"# Live pack\n\n- **Title:** {strategy['title']}\n- **Thumbnail Text:** {strategy['thumbnail_text']}\n\n"
                    f"## Description\n\n{strategy['description_opening']}\n", encoding="utf-8")
    thumb = youtube / "thumbnail.png"
    if not thumb.is_file():  # a hand-made thumbnail is kept, as in qc_passed
        run_tool("render_brand_kit.mjs", "--asset", "thumbnail", "--channel", job.channel_path,
                 "--title", str(strategy["thumbnail_text"]).strip(), "--out", thumb, "--json")
    return pack, {"thumbnail": thumb.is_file()}


RUNNERS = {"targets_ok": stage_targets_ok, "live_ready": stage_live_ready}
