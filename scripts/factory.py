#!/usr/bin/env python3
"""factory.py — The single operator entry point for CONTENTY.

  new      open a job for a channel            run      execute gates up to --stop-at
  status   list jobs and their next stage      check    re-verify every receipt hash
  approve  director sign-off (human only)      short    cut one 9:16 clip from a job
  archive  drop intermediates of a shipped job

  init     create your studio folder           channel-add  add a channel to it

Personal material lives in the studio (`$CONTENTY_STUDIO`, default `<repo>/studio`,
ignored by Git): `PROFILE.md`, one folder per channel, and `jobs/`. See `studio.py`.
Every passed stage is recorded by `stage_gate.py`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_targets
from factory_flow import APPROVED_KEY, FLOWS, RUNNERS as FLOW_RUNNERS, Job, StageError, load_manifest, run_tool
from stage_gate import sha256_file
from studio import (StudioError, channel_lock, create_channel, create_studio, jobs_root, list_channels,
                    profile_path, slugify, studio_root, wizard_channel, wizard_init)

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNERS = {**FLOW_RUNNERS, **factory_targets.RUNNERS}
REQUIRED_CHANNEL_KEYS = ("channel_id", "lang", "video", "audio")
ARCHIVE_DIRS = ("02-cut", "03-graphics/frames", "03-graphics/canary", "04-audio/tts-raw")


def _emit(as_json: bool, payload: dict, text: str) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2) if as_json else text)


def _fail(as_json: bool, code: str, message: str, exit_code: int = 2) -> int:
    print(json.dumps({"ok": False, "error": {"code": code, "message": message}}, ensure_ascii=False) if as_json
          else f"ERROR [{code}]: {message}", file=sys.stderr)
    return exit_code


def _load_state(job_dir: Path) -> dict:
    return json.loads((job_dir / "state.json").read_text(encoding="utf-8-sig"))


def _save_state(job_dir: Path, state: dict) -> None:
    (job_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_job(job_id: str) -> tuple[Job, dict]:
    job_dir = jobs_root() / job_id
    if not (job_dir / "state.json").is_file():
        raise StageError("JOB_NOT_FOUND", f"No job state at {job_dir / 'state.json'}")
    state = _load_state(job_dir)
    ch_path = channel_lock(str(state.get("channel_id")))
    if not ch_path.is_file():
        raise StageError("CHANNEL_LOCK_MISSING", f"Channel lock not found: {ch_path}")
    fmt = str(state.get("format") or "faceless")
    if fmt not in FLOWS:
        raise StageError("UNKNOWN_FORMAT", f"state.json format '{fmt}' is not one of {sorted(FLOWS)}")
    channel = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    return Job(job_dir, ch_path, channel, fmt, factory_targets.resolve_targets(state), factory_targets.resolve_flow(state)), state


def _next_stage(state: dict) -> str | None:
    flow = factory_targets.resolve_flow(state)
    cur = state.get("current_stage")
    if cur == "done":
        return None
    idx = flow.index(cur) + 1 if cur in flow else 0
    return flow[idx] if idx < len(flow) else None


def cmd_new(args: argparse.Namespace) -> int:
    ch_path = channel_lock(args.channel)
    if not ch_path.is_file():
        return _fail(args.json, "CHANNEL_LOCK_MISSING", f"{ch_path} does not exist. Add the channel with `factory.py channel-add`.")
    channel = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    required = REQUIRED_CHANNEL_KEYS + (("tts",) if args.format == "faceless" else ())
    missing = [k for k in required if k not in channel]
    if missing or channel.get("channel_id") != args.channel:
        return _fail(args.json, "CHANNEL_LOCK_INVALID", f"{ch_path}: missing keys {missing} or channel_id != '{args.channel}'")
    try:
        targets = factory_targets.validate_targets(args.target or list(factory_targets.DEFAULT_TARGETS), args.format, channel)
    except StageError as exc:
        return _fail(args.json, exc.code, exc.message)
    slug = slugify(args.topic, 32) or "job"
    job_id = args.job_id or f"{dt.date.today().isoformat()}-{args.channel}-{slug}"
    try:
        run_tool("init_project.py", job_id, "--channel", ch_path, "--base", jobs_root(), "--format", args.format, "--topic", args.topic)
        job_dir = jobs_root() / job_id
        _save_state(job_dir, {**_load_state(job_dir), "targets": list(targets), "flow": list(FLOWS[args.format])})
        run_tool("build_publish_pack.py", job_dir)  # creates the metadata starters the data_ok gate asks for
    except StageError as exc:
        return _fail(args.json, exc.code, exc.message)
    _emit(args.json, {"ok": True, "job_id": job_id, "job_dir": str(job_dir)}, f"Job opened: {job_id} -> {job_dir}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    rows = []
    root = jobs_root()
    for state_path in sorted(root.glob("*/state.json")) if root.is_dir() else []:
        state = _load_state(state_path.parent)
        rows.append({
            "job_id": state_path.parent.name, "channel_id": state.get("channel_id"), "format": state.get("format"),
            "topic": state.get("topic"), "current_stage": state.get("current_stage"), "next_stage": _next_stage(state),
        })
    channels = list_channels()
    open_rows = [r for r in rows if r["current_stage"] != "done"]
    if not studio_root().is_dir():
        text = f"No studio at {studio_root()}. First run: `python scripts/factory.py init` (agents: load skills/onboarding)."
        _emit(args.json, {"studio": None, "channels": [], "jobs": []}, text)
        return 0
    profile = "ok" if profile_path().is_file() else "MISSING - run `factory.py init` or the onboarding skill"
    lines = [f"Studio: {studio_root()} (profile: {profile})", f"Channels ({len(channels)}): {', '.join(channels) or '-'}",
             f"Jobs: {len(open_rows)} open / {len(rows)} total"]
    lines += [f"  - {r['job_id']} [{r['channel_id']}/{r['format']}] {r['current_stage']} -> {r['next_stage'] or '-'}" for r in open_rows]
    _emit(args.json, {"studio": str(studio_root()), "channels": channels, "jobs": rows}, "\n".join(lines))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    try:
        profile = create_studio(*wizard_init(args))
    except StudioError as exc:
        return _fail(args.json, exc.code, exc.message)
    _emit(args.json, {"ok": True, "profile": str(profile)},
          f"Studio created: {profile.parent}\nNext: fill in {profile.name}, then `factory.py channel-add`.")
    return 0


def cmd_channel_add(args: argparse.Namespace) -> int:
    try:
        target = create_channel(*wizard_channel(args))
    except StudioError as exc:
        return _fail(args.json, exc.code, exc.message)
    _emit(args.json, {"ok": True, "channel_dir": str(target)},
          f"Channel created: {target}\nNext: write CHANNEL.md and STRATEGY.md there, then `factory.py new --channel {target.name} --topic ...`.")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    try:
        job, state = load_job(args.job_id)
    except StageError as exc:
        return _fail(args.json, exc.code, exc.message)
    flow = job.flow
    for name in (args.stop_at, args.from_stage):
        if name and name not in flow:
            return _fail(args.json, "STAGE_NOT_IN_FLOW", f"'{name}' is not a stage of the {job.fmt} flow {list(flow)}")
    cur = state.get("current_stage")
    start = flow.index(args.from_stage) if args.from_stage else (flow.index(cur) + 1 if cur in flow else 0)
    stop = flow.index(args.stop_at or "targets_ok")
    passed: list[str] = []
    for stage in flow[start: stop + 1]:
        try:
            artifact, metrics = RUNNERS[stage](job)
            run_tool("stage_gate.py", "record", "--job-dir", job.dir, "--stage", stage, "--verdict", "PASS",
                     "--artifact", artifact, "--channel", job.channel_path, "--metrics-json", json.dumps(metrics))
        except StageError as exc:
            payload = {"ok": False, "job_id": args.job_id, "passed": passed, "failed_stage": stage,
                       "error": {"code": exc.code, "message": exc.message}}
            _emit(args.json, payload, f"[RUN FAIL] {stage}: [{exc.code}] {exc.message}" + (f"\n  passed before: {passed}" if passed else ""))
            return 1
        passed.append(stage)
        if not args.json:
            print(f"[PASS] {stage}", flush=True)
    state = _load_state(job.dir)
    _emit(args.json, {"ok": True, "job_id": args.job_id, "passed": passed, "current_stage": state.get("current_stage"),
                      "next_stage": _next_stage(state)},
          f"[RUN OK] {args.job_id}: now at {state.get('current_stage')} (next: {_next_stage(state) or '-'})")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    try:
        job, state = load_job(args.job_id)
    except StageError as exc:
        return _fail(args.json, exc.code, exc.message)
    if state.get("current_stage") == "done":
        return _fail(args.json, "JOB_ARCHIVED", "Archived jobs keep receipts as history only; their artifacts were removed.")
    stages = sorted(p.stem for p in (job.dir / "receipts").glob("*.json"))
    results: dict[str, bool] = {}
    for stage in stages:
        try:
            run_tool("stage_gate.py", "verify", "--job-dir", job.dir, "--stage", stage, "--channel", job.channel_path)
            results[stage] = True
        except StageError:
            results[stage] = False
    ok = bool(results) and all(results.values())
    _emit(args.json, {"ok": ok, "job_id": args.job_id, "stages": results},
          f"[CHECK {'PASS' if ok else 'FAIL'}] {args.job_id}: " + ", ".join(f"{s}={'ok' if v else 'FAIL'}" for s, v in results.items()))
    return 0 if ok else 1


def cmd_approve(args: argparse.Namespace) -> int:
    job_dir = jobs_root() / args.job_id
    manifest_path = job_dir / "07-publish" / "publish-manifest.json"
    if not manifest_path.is_file():
        return _fail(args.json, "MANIFEST_MISSING", f"{manifest_path} not found")
    manifest = load_manifest(job_dir)
    if manifest["qc_summary"].get("all_gates_passed") is not True:
        return _fail(args.json, "GATES_NOT_PASSED", "Cannot approve: qc_summary.all_gates_passed is not true.", 1)
    try:
        state = _load_state(job_dir)
        if state.get("current_stage") != "targets_ok":
            return _fail(args.json, "NOT_READY_FOR_APPROVAL", f"Job is at '{state.get('current_stage')}'; run it through targets_ok first.", 1)
    except FileNotFoundError:
        return _fail(args.json, "JOB_NOT_FOUND", f"No job state at {job_dir}")
    manifest["qc_summary"][APPROVED_KEY] = sha256_file(job_dir / "07-publish" / "artifacts.json")
    manifest["qc_summary"]["director_approved"] = True
    manifest["status"] = "approved"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _emit(args.json, {"ok": True, "job_id": args.job_id, "director_approved": True},
          f"Approved: {args.job_id}. Upload the private draft with `factory.py run {args.job_id} --stop-at uploaded_private`.")
    return 0


def cmd_short(args: argparse.Namespace) -> int:
    try:
        job, _state = load_job(args.job_id)
        cut_dir = job.dir / "02-cut"
        source = cut_dir / "clean.mp4" if (cut_dir / "clean.mp4").is_file() else job.exports / "final.mp4"
        if not source.is_file():
            raise StageError("SOURCE_MISSING", "Render the job first (no 02-cut/clean.mp4 or 05-exports/final.mp4).")
        index = len(list(job.exports.glob("short-[0-9][0-9].mp4"))) + 1
        stem = f"short-{index:02d}"
        cut_args: list[object] = [source, cut_dir / f"{stem}-cut.mp4", "--start", args.start, "--end", args.end]
        words = next(iter(sorted(cut_dir.glob("*_timed.json"))), None)
        if words is not None:
            cut_args += ["--words", words]
        run_tool("cut_segment.py", *cut_args)
        run_tool("reframe_vertical.py", cut_dir / f"{stem}-cut.mp4", cut_dir / f"{stem}-vert.mp4", "--ratio", "9:16", "--mode", args.mode)
        final_args: list[object] = [cut_dir / f"{stem}-vert.mp4", job.exports / f"{stem}.mp4", "--profile", "shorts"]
        if args.ass is not None:
            final_args += ["--ass", args.ass]
        run_tool("finalize.py", *final_args)
        qc_args: list[object] = [job.exports / f"{stem}.mp4", "--profile", "shorts",
                                 "--contact-sheet", job.exports / f"{stem}-sheet.jpg", "--out-report", job.exports / f"{stem}.report.json"]
        if job.fmt == "faceless":
            qc_args.append("--skip-visual-scan")  # same reason as the long render: held slides are frozen by design
        run_tool("qc_gate.py", *qc_args)
    except StageError as exc:
        return _fail(args.json, exc.code, exc.message, 1)
    _emit(args.json, {"ok": True, "output": str(job.exports / f"{stem}.mp4")}, f"Short ready: {job.exports / f'{stem}.mp4'}")
    return 0


def cmd_archive(args: argparse.Namespace) -> int:
    job_dir = jobs_root() / args.job_id
    if not (job_dir / "state.json").is_file():
        return _fail(args.json, "JOB_NOT_FOUND", f"No job state at {job_dir}")
    state = _load_state(job_dir)
    if state.get("current_stage") != "uploaded_private" and not args.force:
        return _fail(args.json, "NOT_SHIPPED", f"Job is at '{state.get('current_stage')}', not uploaded_private. Pass --force to archive anyway.", 1)
    if not any((job_dir / "07-publish").rglob("*.mp4")):
        return _fail(args.json, "PUBLISH_PACK_EMPTY", "07-publish/ holds no video; refusing to delete the only render.", 1)
    removed = []
    for rel in ARCHIVE_DIRS:
        if (job_dir / rel).is_dir():
            shutil.rmtree(job_dir / rel)
            removed.append(rel)
    for mp4 in (job_dir / "05-exports").glob("*.mp4"):
        mp4.unlink()
        removed.append(f"05-exports/{mp4.name}")
    state["current_stage"] = "done"
    _save_state(job_dir, state)
    _emit(args.json, {"ok": True, "job_id": args.job_id, "removed": removed},
          f"Archived {args.job_id}: removed {len(removed)} intermediate item(s); 01-raw, 06-metadata, 07-publish kept.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY factory operator CLI", allow_abbrev=False)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name: str, handler, with_job: bool = True) -> argparse.ArgumentParser:
        p = sub.add_parser(name, allow_abbrev=False)
        if with_job:
            p.add_argument("job_id")
        p.add_argument("--json", action="store_true")
        p.set_defaults(handler=handler)
        return p

    p_init = add("init", cmd_init, with_job=False)
    p_init.add_argument("--name", default=None)
    p_init.add_argument("--about", default=None)
    p_init.add_argument("--language", default=None)
    p_ch = add("channel-add", cmd_channel_add, with_job=False)
    p_ch.add_argument("--id", default=None)
    p_ch.add_argument("--name", default=None)
    p_ch.add_argument("--language", default=None)
    p_ch.add_argument("--format", choices=["faceless", "recorded"], default=None)
    p_ch.add_argument("--tts-backend", choices=["kokoro", "piper", "chatterbox", "edge"], default=None)
    p_ch.add_argument("--voice", default=None)
    p_new = add("new", cmd_new, with_job=False)
    p_new.add_argument("--channel", required=True, help="Channel folder name inside the studio")
    p_new.add_argument("--topic", required=True)
    p_new.add_argument("--format", choices=sorted(FLOWS), default="faceless")
    p_new.add_argument("--target", action="append", default=None, help="<platform>:<format>, repeatable (default: youtube:long); first is the master")
    p_new.add_argument("--job-id", default=None)
    add("status", cmd_status, with_job=False)
    p_run = add("run", cmd_run)
    p_run.add_argument("--stop-at", default=None, help="Last stage to run (default: targets_ok; uploads need uploaded_private)")
    p_run.add_argument("--from", dest="from_stage", default=None, help="Redo from this stage (after editing inputs)")
    add("check", cmd_check)
    add("approve", cmd_approve)
    p_short = add("short", cmd_short)
    p_short.add_argument("--start", type=float, required=True)
    p_short.add_argument("--end", type=float, required=True)
    p_short.add_argument("--mode", default="blur_pad", choices=["auto", "blur_pad", "letterbox", "center_crop", "split_dual", "track"])
    p_short.add_argument("--ass", type=Path, default=None, help="Karaoke .ass to burn (from caption_and_chapters.py)")
    p_arc = add("archive", cmd_archive)
    p_arc.add_argument("--force", action="store_true")

    args = parser.parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
