#!/usr/bin/env python3
"""OBS machine health check. Prints JSON; every check is {status: ok|warn|fail|info, ...}.

Usage: python scripts/obs_health.py [--record-path PATH] [--min-free-gb N]

Read-only. Needs no websocket; if OBS is running with websocket enabled, run
`obs_ws.py status` as well for live state.
"""
from __future__ import annotations

import ctypes
import glob
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def sh(*cmd: str) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def arg(name: str, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def config_dir() -> Path | None:
    appdata = os.environ.get("APPDATA", "")
    candidates = [
        os.environ.get("OBS_CONFIG_PATH", ""),
        os.path.join(appdata, "obs-studio") if appdata else "",
        "~/.config/obs-studio",
        "~/.var/app/com.obsproject.Studio/config/obs-studio",
        "~/snap/obs-studio/current/.config/obs-studio",
    ]
    for c in candidates:
        if c and (Path(c).expanduser() / "global.ini").exists():
            return Path(c).expanduser()
    return None


def ver_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def _win_obs_path() -> Path | None:
    found = shutil.which("obs64")
    if found:
        return Path(found)
    for cand in (
        Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "obs-studio" / "bin" / "64bit" / "obs64.exe",
    ):
        if cand.is_file():
            return cand
    return None


def check_install() -> dict:
    out: dict = {}
    if platform.system() == "Windows":
        obs_exe = _win_obs_path()
        if not obs_exe:
            return {"status": "fail", "detail": "OBS not installed"}
        ps_ver = sh(
            "powershell", "-NoProfile", "-Command",
            f"(Get-Item '{obs_exe}').VersionInfo.ProductVersion",
        )
        out = {"type": "windows", "installed": ps_ver or "installed", "path": str(obs_exe)}
    else:
        pkg = sh("dpkg-query", "-W", "-f=${Version}", "obs-studio")
        flat = sh("flatpak", "info", "com.obsproject.Studio")
        if pkg:
            out = {"type": "native", "installed": pkg}
            policy = sh("apt-cache", "policy", "obs-studio")
            cand = re.search(r"Candidate:\s*(\S+)", policy)
            out["apt_candidate"] = cand.group(1) if cand else None
            lists = glob.glob("/var/lib/apt/lists/*_Packages*")
            age_days = round((time.time() - max(map(os.path.getmtime, lists))) / 86400, 1) if lists else None
            out["apt_lists_age_days"] = age_days
            out["apt_source"] = "ppa:obsproject" if "obsproject" in policy else (
                "not in apt lists (run `sudo apt update`, then recheck)"
                if re.search(r"\*\*\*.*\n\s+100 /var/lib/dpkg/status\s*$", policy) else "distro archive"
            )
        elif flat:
            m = re.search(r"Version:\s*(\S+)", flat)
            out = {"type": "flatpak", "installed": m.group(1) if m else "?"}
        elif shutil.which("obs"):
            out = {"type": "other", "installed": sh("obs", "--version")}
        else:
            return {"status": "fail", "detail": "OBS not installed"}

    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/obsproject/obs-studio/releases/latest",
            headers={"User-Agent": "obs-mgmt-health"},
        )
        out["upstream_latest"] = json.load(urllib.request.urlopen(req, timeout=10))["tag_name"]
    except Exception as e:
        out["upstream_latest"] = None
        out["upstream_error"] = str(e)[:120]

    inst_ver = ver_tuple(str(out.get("installed", "")))
    up_ver = ver_tuple(str(out.get("upstream_latest") or ""))
    behind = bool(inst_ver and up_ver and inst_ver < up_ver)
    out["status"] = "warn" if behind or "not in apt lists" in str(out.get("apt_source")) else "ok"
    return out


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def check_running(cfg: Path | None) -> dict:
    if platform.system() == "Windows":
        running = "obs64.exe" in sh("tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH").lower()
    else:
        running = bool(sh("pgrep", "-x", "obs").split())
    ws: dict = {}
    f = cfg / "plugin_config/obs-websocket/config.json" if cfg else None
    if f and f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        ws = {"enabled": d.get("server_enabled"), "port": d.get("server_port"), "auth": d.get("auth_required")}
    listening = bool(ws.get("port")) and _port_open(int(ws["port"]))
    return {
        "status": "ok" if ws.get("enabled") else "warn",
        "obs_running": running,
        "websocket": ws,
        "websocket_listening": listening,
    }


def check_storage(cfg: Path | None, record_path: str | None, min_free: float) -> dict:
    path = Path(record_path).expanduser() if record_path else None
    if not path and cfg:
        for ini in sorted((cfg / "basic/profiles").glob("*/basic.ini")):
            m = re.search(r"^(?:FilePath|RecFilePath)=(.+)$", ini.read_text(encoding="utf-8", errors="replace"), re.M)
            if m:
                path = Path(m.group(1))
                break
    path = path or Path.home()
    target = path if path.exists() else path.parent
    if not target.exists():
        target = Path.home()
    free = shutil.disk_usage(target).free / 1e9
    return {
        "status": "ok" if path.exists() and free >= min_free else "warn",
        "record_path": str(path),
        "exists": path.exists(),
        "free_gb": round(free, 1),
    }


def check_devices() -> dict:
    if platform.system() == "Windows":
        return {"status": "info", "platform": "Windows", "detail": "Use OBS sources / DirectShow for device listing"}
    cams = sorted(glob.glob("/dev/v4l/by-id/*-video-index0"))
    mics = [
        l.split("\t")[1]
        for l in sh("pactl", "list", "short", "sources").splitlines()
        if "\t" in l and ".monitor" not in l
    ]
    return {
        "status": "ok" if cams and mics else "warn",
        "cameras": cams,
        "microphones": mics,
        "default_source": sh("pactl", "get-default-source"),
        "session": os.environ.get("XDG_SESSION_TYPE"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP"),
    }


def check_encoders() -> dict:
    if platform.system() == "Windows":
        ff = shutil.which("ffmpeg")
        if not ff:
            return {"status": "info", "platform": "Windows", "hw_encoders": []}
        enc_txt = sh(ff, "-hide_banner", "-encoders")
        hw = [name for name in ("h264_nvenc", "h264_qsv", "h264_amf") if name in enc_txt]
        return {"status": "ok" if hw else "info", "platform": "Windows", "hw_encoders": hw}
    render = glob.glob("/dev/dri/renderD*")
    vainfo = sh("vainfo") if shutil.which("vainfo") else None
    h264 = bool(vainfo and "VAProfileH264" in vainfo and "VAEntrypointEncSlice" in vainfo)
    return {
        "status": "ok" if h264 else "info",
        "render_nodes": render,
        "vaapi_h264_encode": h264 if vainfo is not None else "unknown (install vainfo)",
    }


BENIGN = re.compile(r"decklink|aja|obs-nvenc|Failed to load '[\w-]+' text for module|usbmuxd|failed to log status")


def check_logs(cfg: Path | None) -> dict:
    logs = sorted((cfg / "logs").glob("*.txt")) if cfg else []
    if not logs:
        return {"status": "info", "detail": "no OBS logs yet"}
    text = logs[-1].read_text(encoding="utf-8", errors="replace")
    lag = re.findall(r"skipped frames due to encoding lag: (\d+) \(([\d.]+)%\)", text)
    render = re.findall(r"frames missed due to rendering lag: (\d+) \(([\d.]+)%\)", text)
    errors = [
        l.split(": ", 1)[-1]
        for l in text.splitlines()
        if re.search(r"\berror\b|failed", l, re.I) and not BENIGN.search(l)
    ]
    worst = max([float(p) for _, p in lag + render] or [0])
    return {
        "status": "warn" if worst > 1 or errors else "ok",
        "latest_log": logs[-1].name,
        "encoding_lag": lag[-3:],
        "rendering_lag": render[-3:],
        "worst_drop_pct": worst,
        "errors": sorted(set(errors))[:10],
    }


def _win_avail_mem_gb() -> float:
    class _MemStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    st = _MemStatus()
    st.dwLength = ctypes.sizeof(st)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.ullAvailPhys / 1e9


def check_system() -> dict:
    cpus = os.cpu_count() or 1
    if not hasattr(os, "getloadavg") or not Path("/proc/meminfo").exists():
        avail = _win_avail_mem_gb() if platform.system() == "Windows" else 0.0
        return {
            "status": "warn" if avail < 2 else "ok",
            "load1": None,
            "cpus": cpus,
            "mem_available_gb": round(avail, 1),
            "max_temp_c": None,
        }
    load1, _, _ = os.getloadavg()
    mem = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(encoding="utf-8"), re.M))
    avail = int(mem.get("MemAvailable", 0)) / 1e6
    temps = []
    for z in glob.glob("/sys/class/thermal/thermal_zone*/temp") + glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        try:
            temps.append(int(Path(z).read_text(encoding="utf-8")) / 1000)
        except (OSError, ValueError):
            pass
    hot = bool(temps and max(temps) > 85)
    return {
        "status": "warn" if load1 > cpus or avail < 2 or hot else "ok",
        "load1": round(load1, 2),
        "cpus": cpus,
        "mem_available_gb": round(avail, 1),
        "max_temp_c": max(temps) if temps else None,
    }


def main() -> None:
    cfg = config_dir()
    checks = {
        "install": check_install(),
        "runtime": check_running(cfg),
        "storage": check_storage(cfg, arg("--record-path", None), float(arg("--min-free-gb", 20))),
        "devices": check_devices(),
        "encoders": check_encoders(),
        "logs": check_logs(cfg),
        "system": check_system(),
    }
    rank = {"ok": 0, "info": 0, "warn": 1, "fail": 2}
    overall = max((c["status"] for c in checks.values()), key=lambda s: rank[s])
    print(json.dumps({"host": platform.node(), "config_dir": str(cfg), "overall": overall, "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
