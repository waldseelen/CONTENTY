#!/usr/bin/env python3
"""stage_gate.py — Fail-closed stage-gate receipt recorder, verifier, and Claude hook guard.

Subcommands:
  record     Compute SHA-256 digests and write receipts/<stage>.json + update state.json
  verify     Verify PASS receipt exists and artifact + channel lock hashes match disk
  hook-check Claude Code PreToolUse/Stop guard blocking unauthorized channel.json (channel lock) edits
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

STAGES = (
    "draft",
    "strategy_ok",
    "live_ready",
    "data_ok",
    "audio_ok",
    "sample_ok",
    "rendered",
    "qc_passed",
    "targets_ok",
    "uploaded_private",
    "done",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_record(args: argparse.Namespace) -> int:
    job_dir = args.job_dir.resolve()
    artifact = args.artifact.resolve()
    if not job_dir.is_dir():
        print(f"ERROR [JOB_DIR_MISSING]: {job_dir}", file=sys.stderr)
        return 2
    if not artifact.is_file():
        print(f"ERROR [ARTIFACT_MISSING]: {artifact}", file=sys.stderr)
        return 2

    channel_sha: str | None = None
    channel_id: str | None = None
    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            print(f"ERROR [CHANNEL_MISSING]: {ch_path}", file=sys.stderr)
            return 2
        ch_data = _load_json(ch_path)
        channel_id = str(ch_data.get("channel_id") or "")
        channel_sha = sha256_file(ch_path)

    metrics: dict = {}
    if args.metrics_json:
        try:
            metrics = json.loads(args.metrics_json)
        except json.JSONDecodeError as exc:
            print(f"ERROR [INVALID_METRICS_JSON]: {exc}", file=sys.stderr)
            return 2

    art_sha = sha256_file(artifact)
    receipt = {
        "schema_version": "1.0.0",
        "job_id": job_dir.name,
        "stage": args.stage,
        "verdict": args.verdict,
        "artifact": str(artifact),
        "artifact_sha256": art_sha,
        "channel_id": channel_id,
        "channel_lock_sha256": channel_sha,
        "metrics": metrics,
        "recorded_at": _now_iso(),
    }
    receipt_path = job_dir / "receipts" / f"{args.stage}.json"
    _write_json(receipt_path, receipt)

    state_path = job_dir / "state.json"
    state = _load_json(state_path) if state_path.is_file() else {
        "schema_version": "1.0.0",
        "job_id": job_dir.name,
        "channel_id": channel_id,
        "channel_lock_sha256": channel_sha,
        "current_stage": "draft",
        "stages": {},
    }
    if channel_id and not state.get("channel_id"):
        state["channel_id"] = channel_id
    if channel_sha and not state.get("channel_lock_sha256"):
        state["channel_lock_sha256"] = channel_sha
    state.setdefault("stages", {})[args.stage] = {
        "status": "passed" if args.verdict == "PASS" else "failed",
        "receipt": f"receipts/{args.stage}.json",
        "artifact_sha256": art_sha,
        "updated_at": receipt["recorded_at"],
    }
    if args.verdict == "PASS":
        state["current_stage"] = args.stage
    _write_json(state_path, state)

    if args.json:
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
    else:
        print(f"[GATE RECORD {args.verdict}] {args.stage} -> {receipt_path}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    job_dir = args.job_dir.resolve()
    receipt_path = job_dir / "receipts" / f"{args.stage}.json"
    failures: list[str] = []

    if not receipt_path.is_file():
        failures.append(f"RECEIPT_MISSING: {receipt_path}")
        payload = {"passed": False, "stage": args.stage, "failures": failures}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[GATE FAIL] {failures[0]}")
        return 1

    try:
        receipt = _load_json(receipt_path)
    except (json.JSONDecodeError, OSError) as exc:
        failures.append(f"RECEIPT_CORRUPT: {exc}")
        payload = {"passed": False, "stage": args.stage, "failures": failures}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[GATE FAIL] {failures[0]}")
        return 1

    if receipt.get("verdict") != "PASS":
        failures.append(f"VERDICT_NOT_PASS: {receipt.get('verdict')}")
    if receipt.get("stage") != args.stage:
        failures.append(f"STAGE_MISMATCH: expected={args.stage}, actual={receipt.get('stage')}")
    if receipt.get("job_id") != job_dir.name:
        failures.append(f"JOB_MISMATCH: expected={job_dir.name}, actual={receipt.get('job_id')}")

    art_str = receipt.get("artifact")
    art_path = Path(art_str) if isinstance(art_str, str) else None
    if not art_path or not art_path.is_file():
        failures.append(f"ARTIFACT_MISSING: {art_str}")
    else:
        live_sha = sha256_file(art_path)
        if live_sha != receipt.get("artifact_sha256"):
            failures.append(f"ARTIFACT_HASH_MISMATCH: expected={receipt.get('artifact_sha256')}, actual={live_sha}")

    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            failures.append(f"CHANNEL_MISSING: {ch_path}")
        else:
            live_ch_sha = sha256_file(ch_path)
            recorded_ch_sha = receipt.get("channel_lock_sha256")
            if not recorded_ch_sha:
                failures.append("CHANNEL_LOCK_MISSING_IN_RECEIPT")
            elif live_ch_sha != recorded_ch_sha:
                failures.append(f"CHANNEL_LOCK_MISMATCH: expected={recorded_ch_sha}, actual={live_ch_sha}")

    passed = len(failures) == 0
    payload = {"passed": passed, "stage": args.stage, "receipt": str(receipt_path), "failures": failures}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[GATE {'PASS' if passed else 'FAIL'}] {args.stage}: {receipt_path}")
        for err in failures:
            print(f"  FAIL: {err}")
    return 0 if passed else 1


def _extract_target_path(tool_input: object) -> str:
    if not isinstance(tool_input, dict):
        return ""
    for key in ("file_path", "path", "target_file", "TargetFile", "AbsolutePath", "FilePath", "Path"):
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


_CHANNEL_JSON_RE = re.compile(r"(?:^|/)(?:channel\.json|channels/[^/]+\.json)$", re.IGNORECASE)  # second form: older flat layout
_SHELL_WRITE_RE = re.compile(r"(>|>>|open\(|write_text|write_bytes|Set-Content|Out-File|Add-Content|sed\s+-i|tee\s|\brm\b|\bdel\b|\bmv\b|\bcp\b|Move-Item|Copy-Item)", re.IGNORECASE)


def _block_channel(target: str) -> int:
    print(
        f"BLOCKED [CHANNEL_LOCK_PROTECTED]: Cannot modify locked channel config '{target}' "
        "without explicit operator LOCK command (CONTENTY_ALLOW_CHANNEL_LOCK_EDIT=1).",
        file=sys.stderr,
    )
    return 2


def cmd_hook_check() -> int:
    try:
        raw = sys.stdin.read().strip()
        if not raw:
            return 0
        if os.environ.get("CONTENTY_ALLOW_CHANNEL_LOCK_EDIT") == "1":
            return 0
        payload = json.loads(raw)
        tool_name = str(payload.get("tool_name") or "")
        tool_input = payload.get("tool_input")

        if tool_name in ("Edit", "Write", "MultiEdit", "edit_file", "write_file", "replace_file_content", "multi_replace_file_content"):
            target = _extract_target_path(tool_input).replace("\\", "/")
            if _CHANNEL_JSON_RE.search(target):
                return _block_channel(target)
        elif tool_name in ("Bash", "run_command") and isinstance(tool_input, dict):
            cmd = str(tool_input.get("command") or tool_input.get("CommandLine") or "").replace("\\", "/")
            if re.search(r"(?:^|[/\s\"'])channel\.json\b|channels/[^/\s]+\.json", cmd, re.IGNORECASE) and _SHELL_WRITE_RE.search(cmd):
                return _block_channel(cmd[:120])
        return 0
    except Exception as exc:
        print(f"BLOCKED [HOOK_INTERNAL_ERROR]: {exc}", file=sys.stderr)
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY Fail-Closed Stage Gate Engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rec = sub.add_parser("record", help="Record a stage-gate receipt with SHA-256")
    p_rec.add_argument("--job-dir", type=Path, required=True)
    p_rec.add_argument("--stage", choices=STAGES, required=True)
    p_rec.add_argument("--verdict", choices=("PASS", "FAIL"), required=True)
    p_rec.add_argument("--artifact", type=Path, required=True)
    p_rec.add_argument("--channel", type=Path, default=None)
    p_rec.add_argument("--metrics-json", default=None)
    p_rec.add_argument("--json", action="store_true")

    p_ver = sub.add_parser("verify", help="Verify stage-gate receipt and SHA-256 integrity")
    p_ver.add_argument("--job-dir", type=Path, required=True)
    p_ver.add_argument("--stage", choices=STAGES, required=True)
    p_ver.add_argument("--channel", type=Path, default=None)
    p_ver.add_argument("--json", action="store_true")

    sub.add_parser("hook-check", help="Claude Code PreToolUse/Stop fail-closed guard")

    args = parser.parse_args()
    if args.cmd == "record":
        return cmd_record(args)
    if args.cmd == "verify":
        return cmd_verify(args)
    if args.cmd == "hook-check":
        return cmd_hook_check()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
