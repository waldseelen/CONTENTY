#!/usr/bin/env python3
"""smoke.py — End-to-end proof that an idea reaches a gated final.mp4.

Runs the real `factory.py` flow in a temp jobs directory. The only stand-in is
the voice: a local stub answers the Kokoro HTTP API with a generated tone, so
no TTS model is needed. Everything else (slide render, assemble, loudness
master, QC gates, publish pack, approval gate) is the production code path.

Usage:  python tests/smoke.py        (needs ffmpeg, node, a Chromium-family browser)
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
JOB_ID = "smoke-job"
STRATEGY = {
    "viewer": "A home baker who has thrown away two flat sourdough loaves.",
    "viewer_problem": "They follow the recipe and the loaf still comes out dense.",
    "promise": "Spot the three mistakes that flatten a first loaf in under a minute.",
    "why_watch_now": "The next bake is this weekend and flour is not free.",
    "hook": "Your loaf came out flat again, but it is not the recipe: 3 mistakes cost you every bake until you fix them.",
    "title_candidates": ["3 Sourdough Mistakes Every Beginner Makes", "Why Your First 3 Loaves Came Out Flat", "Stop Wasting Flour on These 3 Mistakes"],
    "title": "3 Sourdough Mistakes Every Beginner Makes",
    "thumbnail_text": "FLAT AGAIN",
    "thumbnail_concept": "A dense, flat loaf next to a tall one, with a red arrow on the flat one.",
    "description_opening": "Three mistakes cause most flat first loaves. Here is how to notice each one before it costs you a bake.",
    "payoff": "A one-line fix for each mistake.",
}
SEGMENTS = ["Welcome to the smoke test.", "This slide checks the render path.", "That is the end of the test."]


def tone_wav(seconds: float, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"".join(
            struct.pack("<h", int(9000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(int(seconds * rate))
        ))
    return buf.getvalue()


class StubTTS(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        payload = tone_wav(1.5 + 0.03 * len(body["input"]))
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args: object) -> None:
        pass


def run(env: dict, *cmd: object) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *map(str, cmd)], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, check=False)


def expect(label: str, res: subprocess.CompletedProcess, code: int) -> None:
    ok = res.returncode == code
    print(f"  [{'ok' if ok else 'FAIL'}] {label} (exit {res.returncode}, expected {code})")
    if not ok:
        print((res.stdout + res.stderr)[-1200:])
        raise SystemExit(1)


def expect_code(label: str, res: subprocess.CompletedProcess, code: int, error_code: str) -> None:
    """Exit code AND the machine-readable error code must both match."""
    expect(label, res, code)
    if error_code not in res.stdout + res.stderr:
        print(f"  [FAIL] {label}: expected error code {error_code}\n{(res.stdout + res.stderr)[-600:]}")
        raise SystemExit(1)


def require(label: str, cond: bool) -> None:
    print(f"  [{'ok' if cond else 'FAIL'}] {label}")
    if not cond:
        raise SystemExit(1)


def main() -> int:
    channel = "smoke-channel"
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubTTS)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    keep = os.environ.get("CONTENTY_SMOKE_KEEP")  # keep the studio for manual inspection (the viewer is tested against it)
    if keep:
        Path(keep).mkdir(parents=True, exist_ok=True)
    with (contextlib.nullcontext(keep) if keep else tempfile.TemporaryDirectory(prefix="contenty-smoke-")) as tmp:
        env = {**os.environ, "CONTENTY_STUDIO": tmp, "KOKORO_URL": f"http://127.0.0.1:{server.server_port}",
               "CONTENTY_SKIP_ASR": "1", "PYTHONIOENCODING": "utf-8"}
        env.pop("STUDIO_JOBS", None)
        job = Path(tmp) / "jobs" / JOB_ID
        factory = SCRIPTS / "factory.py"
        print(f"SMOKE: studio={tmp}")

        expect("status before init", run(env, factory, "status"), 0)
        expect("factory init", run(env, factory, "init", "--name", "Smoke Tester", "--about", "Automated end-to-end run.", "--language", "en"), 0)
        expect("init refuses to overwrite a profile", run(env, factory, "init", "--name", "x", "--about", "y", "--language", "en"), 2)
        expect("channel-add (faceless)", run(env, factory, "channel-add", "--id", channel, "--name", "Smoke Channel", "--language", "en",
                                              "--format", "faceless", "--tts-backend", "kokoro", "--voice", "af_heart"), 0)
        expect("channel-add (recorded)", run(env, factory, "channel-add", "--id", "smoke-rec", "--name", "Smoke Rec", "--language", "en", "--format", "recorded"), 0)
        expect("faceless job refused on a recorded channel", run(env, factory, "new", "--channel", "smoke-rec", "--topic", "x", "--job-id", "nope"), 2)
        expect_code("unknown target refused", run(env, factory, "new", "--channel", channel, "--topic", "x", "--job-id", "nope", "--target", "nope:long"), 2, "TARGET_UNKNOWN")
        expect("factory new", run(env, factory, "new", "--channel", channel, "--topic", "smoke test", "--job-id", JOB_ID,
                                  "--target", "youtube:long", "--target", "youtube:short", "--target", "x:clip"), 0)
        opened = json.loads((job / "state.json").read_text(encoding="utf-8"))
        require("state.json carries targets and flow", opened["targets"] == ["youtube:long", "youtube:short", "x:clip"] and "targets_ok" in opened["flow"])
        res = run(env, factory, "run", JOB_ID)
        expect("run blocked by the strategy gate", res, 1)
        if "STRATEGY_INCOMPLETE" not in res.stderr + res.stdout:
            print("  [FAIL] expected STRATEGY_INCOMPLETE")
            return 1
        expect("social_qc rejects an empty pack", run(env, SCRIPTS / "social_qc.py", job), 1)

        (job / "06-metadata" / "narration.json").write_text(json.dumps({"segments": [{"text": t} for t in SEGMENTS]}), encoding="utf-8")
        (job / "03-graphics" / "slides.json").write_text(
            json.dumps({"slides": [{"headline": f"Step {i}", "body": t, "alt": t} for i, t in enumerate(SEGMENTS, 1)]}), encoding="utf-8")
        (job / "00-source" / "strategy.json").write_text(json.dumps(STRATEGY), encoding="utf-8")

        expect("factory run -> qc_passed", run(env, factory, "run", JOB_ID, "--stop-at", "qc_passed"), 0)
        state = json.loads((job / "state.json").read_text(encoding="utf-8"))
        made = (job / "05-exports" / "final.mp4").is_file() and (job / "07-publish" / "youtube" / "thumbnail.png").is_file()
        if state["current_stage"] != "qc_passed" or not made:
            print(f"  [FAIL] expected current_stage=qc_passed with final.mp4 and thumbnail.png, got {state['current_stage']}")
            return 1
        expect("factory check (receipt hashes)", run(env, factory, "check", JOB_ID), 0)
        expect("publish blocked before approval", run(env, SCRIPTS / "publish_adapter.py", job), 1)
        expect_code("approve refused before targets_ok", run(env, factory, "approve", JOB_ID), 1, "NOT_READY_FOR_APPROVAL")
        expect_code("targets_ok blocked without clips.json", run(env, factory, "run", JOB_ID), 1, "CLIPS_MISSING")
        clips = {"clips": [{"id": "c1", "start": 1, "end": 5, "targets": ["youtube:short", "x:clip"], "title": "Flat loaf, fixed",
                            "caption": "One moment from the test video.", "why": "It stands alone as a single beat."}]}
        (job / "00-source" / "clips.json").write_text(json.dumps(clips), encoding="utf-8")
        expect("factory run -> targets_ok", run(env, factory, "run", JOB_ID), 0)
        artifacts_path = job / "07-publish" / "artifacts.json"
        listed = {a["id"]: a for a in json.loads(artifacts_path.read_text(encoding="utf-8"))["artifacts"]}
        short, clip = listed["c1-youtube-short"], listed["c1-x-clip"]
        require("artifacts.json lists master + 2 clip videos", {"master-video", "master-thumbnail", "master-metadata"} <= set(listed)
                and sum(1 for a in listed.values() if a["kind"] == "video") == 3)
        require("youtube:short is vertical", short["height"] > short["width"] and (job / short["path"]).is_file())
        require("x:clip keeps the horizontal shape", clip["width"] > clip["height"] and clip["path"] == "07-publish/x/c1-clip.mp4")
        expect("factory check (receipt hashes)", run(env, factory, "check", JOB_ID), 0)
        expect_code("upload stage blocked before approval", run(env, factory, "run", JOB_ID, "--stop-at", "uploaded_private"), 1, "NOT_APPROVED")
        expect("factory approve", run(env, factory, "approve", JOB_ID), 0)
        original = artifacts_path.read_bytes()
        artifacts_path.write_bytes(original + b"\n")
        expect_code("upload refused after artifacts.json changed", run(env, factory, "run", JOB_ID, "--stop-at", "uploaded_private"), 1, "APPROVAL_STALE")
        artifacts_path.write_bytes(original)
        attempt = job / "05-exports" / "upload_attempt.json"
        attempt.write_text("{}", encoding="utf-8")
        expect_code("upload refused after an unconfirmed attempt", run(env, factory, "run", JOB_ID, "--stop-at", "uploaded_private"), 1, "UPLOAD_OUTCOME_UNKNOWN")
        attempt.unlink()
        expect("publish dry-run after approval", run(env, SCRIPTS / "publish_adapter.py", job, "--adapter", "youtube"), 0)
        expect("factory short", run(env, factory, "short", JOB_ID, "--start", 1, "--end", 6), 0)

        live = Path(tmp) / "jobs" / "smoke-live"
        expect("live job on a channel without tts", run(env, factory, "new", "--channel", "smoke-rec", "--topic", "live test", "--job-id", "smoke-live",
                                                         "--format", "live", "--target", "youtube:live"), 0)
        (live / "00-source" / "strategy.json").write_text(json.dumps(STRATEGY), encoding="utf-8")
        expect("live job -> live_ready", run(env, factory, "run", "smoke-live", "--stop-at", "live_ready"), 0)
        require("live-pack.md and thumbnail.png exist", (live / "07-publish" / "youtube" / "live-pack.md").is_file()
                and (live / "07-publish" / "youtube" / "thumbnail.png").is_file())
        expect("transcribe rejects unknown --out", run(env, SCRIPTS / "transcribe.py", job / "05-exports" / "final.mp4", "--out", "x.json"), 2)
    server.shutdown()
    print("SMOKE PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
