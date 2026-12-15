#!/usr/bin/env python3
"""grabshot.py — Save clipboard image as PNG to workspace screenshots folder.

Cross-platform replacement for grabshot.sh (Windows / Linux Wayland & X11 / macOS).

Usage:
  python scripts/grabshot.py [optional-name]
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def save_windows(out: Path) -> bool:
    try:
        from PIL import ImageGrab

        img = ImageGrab.grabclipboard()
        if img is not None and hasattr(img, "save"):
            img.save(out, "PNG")
            return out.is_file() and out.stat().st_size > 0
    except Exception:
        pass

    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        return False
    escaped = str(out).replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$img = [System.Windows.Forms.Clipboard]::GetImage(); "
        "if ($null -eq $img) { exit 2 }; "
        f"$img.Save('{escaped}', [System.Drawing.Imaging.ImageFormat]::Png)"
    )
    res = subprocess.run([ps, "-NoProfile", "-Command", script], capture_output=True, check=False)
    return res.returncode == 0 and out.is_file() and out.stat().st_size > 0


def save_macos(out: Path) -> bool:
    osa = shutil.which("osascript")
    if not osa:
        return False
    escaped = str(out).replace('"', '\\"')
    apple = f'''
set outFile to POSIX file "{escaped}"
try
    set pngData to (the clipboard as «class PNGf»)
on error
    error "NO_IMAGE"
end try
set fh to open for access outFile with write permission
set eof fh to 0
write pngData to fh
close access fh
'''
    res = subprocess.run([osa, "-e", apple], capture_output=True, check=False)
    return res.returncode == 0 and out.is_file() and out.stat().st_size > 0


def save_linux(out: Path) -> bool:
    wl = shutil.which("wl-paste")
    if wl:
        types = subprocess.run([wl, "--list-types"], capture_output=True, text=True, check=False)
        if types.returncode == 0 and "image/png" in types.stdout:
            data = subprocess.run([wl, "--type", "image/png"], capture_output=True, check=False)
            if data.returncode == 0 and data.stdout:
                out.write_bytes(data.stdout)
                return True
    xclip = shutil.which("xclip")
    if xclip:
        data = subprocess.run([xclip, "-selection", "clipboard", "-t", "image/png", "-o"], capture_output=True, check=False)
        if data.returncode == 0 and data.stdout:
            out.write_bytes(data.stdout)
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Save clipboard PNG screenshot to disk")
    parser.add_argument("name", nargs="?", default=None, help="Output filename stem")
    args = parser.parse_args()

    base = Path(os.environ.get("STUDIO_JOBS") or Path("workspace") / "02-cleaned")
    out_dir = base / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.name or f"shot_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out = out_dir / f"{stem}.png"

    sysname = platform.system()
    ok = save_windows(out) if sysname == "Windows" else save_macos(out) if sysname == "Darwin" else save_linux(out)
    if not ok:
        if out.exists() and out.stat().st_size == 0:
            out.unlink()
        print("Panoda PNG gorsel bulunamadi veya desteklenen pano araci yok.", file=sys.stderr)
        return 1

    size_kb = out.stat().st_size / 1024
    print(f"saved: {out} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
