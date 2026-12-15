#!/usr/bin/env python3
"""check_repo.py — Cross-platform repository hygiene and syntax gate.

Checks:
  1. py_compile on every scripts/*.py file
  2. Zero legacy .sh files in scripts/
  3. Root LICENSE file exists
  4. Zero Obsidian [[wikilinks]] in Markdown files
  5. Zero hardcoded personal machine paths in repo files
  6. Valid JSON in brand/, templates/, plugins/, scripts/
"""
from __future__ import annotations

import json
import py_compile
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IGNORE_DIRS = {".git", "node_modules", ".venv", "jobs", "__pycache__", "_library", "studio", "temp", ".next"}
WIKILINK_RE = re.compile(r"\[\[[^\]]+\]\]")
PERSONAL_PATH_RE = re.compile(r"Users[/\\]HP|/home/hp", re.IGNORECASE)


def iter_files(exts: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    for path in REPO_ROOT.rglob("*"):
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in exts:
            found.append(path)
    return sorted(found)


def main() -> int:
    failures: list[str] = []

    py_files = sorted((REPO_ROOT / "scripts").glob("*.py"))
    for py_file in py_files:
        try:
            py_compile.compile(str(py_file), doraise=True)
        except py_compile.PyCompileError as exc:
            failures.append(f"py_compile failed ({py_file.name}): {exc.msg}")

    mjs_files = sorted((REPO_ROOT / "scripts").glob("*.mjs"))
    node_bin = shutil.which("node")
    if mjs_files and node_bin:
        for mjs_file in mjs_files:
            res = subprocess.run([node_bin, "--check", str(mjs_file)], capture_output=True, text=True, check=False)
            if res.returncode != 0:
                failures.append(f"node --check failed ({mjs_file.name}): {res.stderr.strip()}")

    sh_files = sorted((REPO_ROOT / "scripts").glob("*.sh"))
    if sh_files:
        failures.append(f"Legacy .sh scripts present: {[p.name for p in sh_files]}")

    if not (REPO_ROOT / "LICENSE").is_file():
        failures.append("Missing root LICENSE file")

    for md_file in iter_files((".md",)):
        text = md_file.read_text(encoding="utf-8", errors="replace")
        hits = WIKILINK_RE.findall(text)
        if hits:
            rel = md_file.relative_to(REPO_ROOT)
            failures.append(f"Obsidian wikilinks in {rel}: {len(hits)} ({hits[0]})")

    self_path = Path(__file__).resolve()
    for text_file in iter_files((".md", ".py", ".json")):
        if text_file.resolve() == self_path:
            continue
        text = text_file.read_text(encoding="utf-8", errors="replace")
        if PERSONAL_PATH_RE.search(text):
            rel = text_file.relative_to(REPO_ROOT)
            failures.append(f"Hardcoded personal path in {rel}")

    json_roots = ("brand", "templates", "plugins", "scripts")
    json_count = 0
    for root_name in json_roots:
        root_dir = REPO_ROOT / root_name
        if not root_dir.is_dir():
            continue
        for jf in sorted(root_dir.rglob("*.json")):
            json_count += 1
            try:
                json.loads(jf.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                rel = jf.relative_to(REPO_ROOT)
                failures.append(f"Invalid JSON in {rel}: {exc}")

    if failures:
        print("CHECK FAIL:")
        for item in failures:
            print(f"  - {item}")
        return 1

    print(
        f"CHECK PASS: {len(py_files)} Python + {len(mjs_files)} MJS scripts checked, "
        f"0 .sh scripts, LICENSE ok, 0 wikilinks, 0 personal paths, {json_count} JSON files valid."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
