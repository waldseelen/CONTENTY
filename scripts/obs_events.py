#!/usr/bin/env python3
"""obs_events.py — Lightweight obs-websocket v5 event listener writing `01-raw/markers.json`.

Records ReplayBufferSaved, RecordStateChanged, and RecordFileChanged events atomically
without loading 148 unfiltered OBS_MCP tools into agent context.

Usage:
  python scripts/obs_events.py --out 01-raw/markers.json [--once]
  python scripts/obs_events.py --out 01-raw/markers.json --test-event replay_saved:01-raw/clip_01.mp4
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
from pathlib import Path

CANDIDATE_CONFIGS = [
    os.environ.get("OBS_CONFIG_PATH", ""),
    os.path.join(os.environ.get("APPDATA", ""), "obs-studio") if os.environ.get("APPDATA") else "",
    "~/.config/obs-studio",
    "~/.var/app/com.obsproject.Studio/config/obs-studio",
    "~/snap/obs-studio/current/.config/obs-studio",
]


def _discover_password() -> str:
    pw = os.environ.get("OBS_WEBSOCKET_PASSWORD")
    if pw is not None:
        return pw
    for cand in CANDIDATE_CONFIGS:
        if not cand:
            continue
        cfg = Path(cand).expanduser()
        ws = cfg / "plugin_config" / "obs-websocket" / "config.json"
        if ws.is_file():
            try:
                data = json.loads(ws.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    return data.get("server_password", "") if data.get("auth_required") else ""
            except (json.JSONDecodeError, OSError):
                continue
    return ""


def _read_markers(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("events"), list):
            return data["events"]
        return []
    except (json.JSONDecodeError, OSError):
        return []


def append_marker_atomic(path: Path, kind: str, clip_path: str | None, state: str | None = None) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    events = _read_markers(path)
    event = {
        "kind": kind,
        "path": clip_path,
        "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if state:
        event["state"] = state
    events.append(event)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(events, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return event


def run_live(out_path: Path, host: str, port: int, once: bool) -> int:
    try:
        import obsws_python as obs
    except ImportError:
        print("HATA: obsws-python kurulu degil (`pip install obsws-python`).", file=sys.stderr)
        return 2

    pw = _discover_password()
    stop_evt = threading.Event()
    lock = threading.Lock()

    try:
        cl = obs.EventClient(host=host, port=port, password=pw)
    except Exception as exc:
        print(f"HATA: OBS WebSocket baglantisi kurulamadi ({host}:{port}): {exc}", file=sys.stderr)
        return 2

    def record(kind: str, path_val: str | None, state_val: str | None = None) -> None:
        with lock:
            ev = append_marker_atomic(out_path, kind, path_val, state=state_val)
            print(json.dumps(ev, ensure_ascii=False), flush=True)
            if once and (kind in ("replay_saved", "record_split") or path_val):
                stop_evt.set()

    def on_replay_buffer_saved(data) -> None:
        record("replay_saved", getattr(data, "saved_replay_path", None))

    def on_record_state_changed(data) -> None:
        record("record_state", getattr(data, "output_path", None), state_val=getattr(data, "output_state", None))

    def on_record_file_changed(data) -> None:
        record("record_split", getattr(data, "new_output_path", None))

    cl.callback.register([on_replay_buffer_saved, on_record_state_changed, on_record_file_changed])
    print(f"OBS olay dinleyicisi aktif ({host}:{port}) -> {out_path}", flush=True)
    try:
        while not stop_evt.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        cl.disconnect()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="OBS WebSocket v5 event marker writer")
    parser.add_argument("--out", type=Path, required=True, help="Output markers.json path")
    parser.add_argument("--host", default=os.environ.get("OBS_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("OBS_PORT", "4455")))
    parser.add_argument("--once", action="store_true", help="Exit after capturing first event")
    parser.add_argument("--test-event", default=None, help="Append synthetic event `<kind>:<path>` and exit")
    args = parser.parse_args()

    if args.test_event:
        if ":" in args.test_event:
            kind, raw_path = args.test_event.split(":", 1)
            clip_path = raw_path or None
        else:
            kind, clip_path = args.test_event, None
        ev = append_marker_atomic(args.out, kind.strip(), clip_path)
        print(json.dumps(ev, ensure_ascii=False))
        return 0

    return run_live(args.out, args.host, args.port, args.once)


if __name__ == "__main__":
    raise SystemExit(main())
