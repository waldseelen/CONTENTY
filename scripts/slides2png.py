#!/usr/bin/env python3
"""slides2png.py — Render a reveal.js deck to per-slide PNGs via decktape (headless Chrome).

Cross-platform replacement for slides2png.sh.

Usage:
  python scripts/slides2png.py DECK.html [OUTDIR] [WIDTHxHEIGHT]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Render reveal.js HTML slides to PNG via decktape")
    parser.add_argument("deck", type=Path, help="Input reveal.js HTML file")
    parser.add_argument("outdir", nargs="?", type=Path, default=Path("slides_png"), help="Output directory")
    parser.add_argument("size", nargs="?", default="1920x1080", help="Screenshot WIDTHxHEIGHT (default: 1920x1080)")
    args = parser.parse_args()

    if not args.deck.is_file():
        print(f"HATA: Sunum dosyasi bulunamadi: {args.deck}", file=sys.stderr)
        return 1

    npx_bin = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx_bin:
        print("HATA: npx (Node.js) bulunamadi.", file=sys.stderr)
        return 1

    args.outdir.mkdir(parents=True, exist_ok=True)
    pdf_out = args.outdir / "_deck.pdf"
    cmd = [
        npx_bin, "-y", "decktape", "reveal",
        "--no-fragments",
        "--screenshots",
        "--screenshots-directory", str(args.outdir),
        "--screenshots-size", args.size,
        "--screenshots-format", "png",
        str(args.deck),
        str(pdf_out),
    ]
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        return res.returncode

    print(f"slides -> {args.outdir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
