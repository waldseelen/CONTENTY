#!/usr/bin/env python3
"""doctor.py — Turnkey cross-platform preflight diagnostics for CONTENTY."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cmd_version(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=5)
        out = (res.stdout or res.stderr).strip().splitlines()
        return out[0] if res.returncode == 0 and out else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _find_browser() -> str | None:
    for env_key in ("PLAYWRIGHT_EXECUTABLE_PATH", "CHROME_BIN"):
        val = os.environ.get(env_key)
        if val and Path(val).is_file():
            return val
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path(local_app) / "Google" / "Chrome" / "Application" / "chrome.exe") if local_app else "",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        str(Path(local_app) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe") if local_app else "",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        "/usr/bin/brave-browser",
        "/usr/bin/chromium",
        "/usr/bin/google-chrome",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return cand
    return None


def _tts_backend_ok(backend: str) -> bool:
    if backend == "kokoro":
        return bool(os.environ.get("KOKORO_URL")) or importlib.util.find_spec("kokoro") is not None
    if backend == "piper":
        return bool(os.environ.get("PIPER_BIN") or shutil.which("piper"))
    if backend == "edge":
        return bool(shutil.which("edge-tts")) or importlib.util.find_spec("edge_tts") is not None
    if backend == "chatterbox":
        return bool(os.environ.get("CHATTERBOX_URL"))
    return False


def channel_requirements(channel_path: Path, browser_path: str | None) -> dict:
    """What this specific channel lock needs before a job can run end to end."""
    channel = json.loads(channel_path.read_text(encoding="utf-8-sig"))
    if not channel.get("tts"):
        return {}  # recorded-only channel: real voice, no slides
    backend = str(channel["tts"].get("backend") or "auto")
    return {
        f"tts:{backend}": {"ok": _tts_backend_ok(backend) if backend != "auto" else any(map(_tts_backend_ok, ("piper", "kokoro", "chatterbox")))},
        "slide_browser": {"ok": bool(browser_path), "path": browser_path},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY Preflight Doctor", allow_abbrev=False)
    parser.add_argument("--channel", type=Path, default=None, help="Also require what this channel.json needs (TTS backend, slide browser)")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    py_ok = sys.version_info >= (3, 11)
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    node_path = shutil.which("node")
    browser_path = _find_browser()
    playwright_pkg = (REPO_ROOT / "node_modules" / "playwright").is_dir()

    core = {
        "python": {"ok": py_ok, "version": platform.python_version(), "executable": sys.executable},
        "ffmpeg": {"ok": bool(ffmpeg_path), "path": ffmpeg_path, "version": _cmd_version(["ffmpeg", "-version"]) if ffmpeg_path else None},
        "ffprobe": {"ok": bool(ffprobe_path), "path": ffprobe_path},
        "node": {"ok": bool(node_path), "path": node_path, "version": _cmd_version(["node", "--version"]) if node_path else None},
    }

    optional = {
        "browser": {"ok": bool(browser_path), "path": browser_path},
        "playwright_node_modules": {"ok": playwright_pkg},
        "faster_whisper": {"ok": importlib.util.find_spec("faster_whisper") is not None},
        "kokoro": {"ok": importlib.util.find_spec("kokoro") is not None},
        "googleapiclient": {"ok": importlib.util.find_spec("googleapiclient") is not None},
        "PIL": {"ok": importlib.util.find_spec("PIL") is not None},
    }

    repo_res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "check_repo.py")],
        capture_output=True, text=True, check=False,
    )
    repo_ok = repo_res.returncode == 0
    core_ok = all(item["ok"] for item in core.values())
    channel_req = channel_requirements(args.channel, browser_path) if args.channel is not None else {}
    passed = core_ok and repo_ok and all(item["ok"] for item in channel_req.values())

    payload = {
        "passed": passed,
        "os": platform.system(),
        "repo_root": str(REPO_ROOT),
        "core": core,
        "optional": optional,
        "channel": channel_req,
        "check_repo": {"ok": repo_ok, "output": (repo_res.stdout or repo_res.stderr).strip()},
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[DOCTOR {'PASS' if passed else 'FAIL'}] OS={payload['os']}")
        for k, v in core.items():
            print(f"  CORE {k:<8}: {'OK' if v['ok'] else 'MISSING'}")
        for k, v in optional.items():
            print(f"  OPT  {k:<24}: {'OK' if v['ok'] else 'missing'}")
        for k, v in channel_req.items():
            print(f"  CHAN {k:<24}: {'OK' if v['ok'] else 'MISSING (required by this channel)'}")
        print(f"  REPO HYGIENE : {'OK' if repo_ok else 'FAIL'} - {payload['check_repo']['output']}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
