#!/usr/bin/env python3
"""install_plugin.py — Package or link contenty-studio for Antigravity or Claude Code.

Cross-platform (Windows / Linux / macOS) replacement for install_plugin.sh.

Usage:
  python scripts/install_plugin.py antigravity
  python scripts/install_plugin.py claude
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SRC = REPO_ROOT / "plugins" / "contenty-studio"
SKILLS_SRC = REPO_ROOT / "skills"


def _remove_target(dst: Path) -> None:
    if dst.is_symlink() or dst.is_file():
        dst.unlink()
    elif dst.exists():
        # On Windows, directory junctions satisfy is_dir() and can be removed via rmdir without deleting target contents
        if platform.system() == "Windows":
            res = subprocess.run(["cmd", "/c", "rmdir", str(dst)], capture_output=True, check=False)
            if res.returncode != 0 and dst.exists():
                shutil.rmtree(dst)
        else:
            shutil.rmtree(dst)


def link_dir(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    _remove_target(dst)
    if platform.system() == "Windows":
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return f"junction -> {dst}"
        shutil.copytree(src, dst)
        return f"copy -> {dst}"
    os.symlink(src, dst)
    return f"symlink -> {dst}"


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def install_antigravity() -> int:
    dest = Path.home() / ".gemini" / "config" / "plugins" / "contenty-studio"
    dest.mkdir(parents=True, exist_ok=True)

    for fname in ("plugin.json", "README.md", "mcp_config.template.json"):
        src_file = PLUGIN_SRC / fname
        if src_file.is_file():
            shutil.copy2(src_file, dest / fname)

    for dname in ("rules", "profiles"):
        src_dir = PLUGIN_SRC / dname
        if src_dir.is_dir():
            copy_tree(src_dir, dest / dname)

    link_mode = link_dir(SKILLS_SRC, dest / "skills")
    print(f"Antigravity plugin installed: {dest} (skills: {link_mode})")
    print(
        "Note: Adapt a profile from plugins/contenty-studio/profiles/ (or mcp_config.template.json) "
        "into ~/.gemini/config/mcp_config.json if optional MCP servers are needed."
    )
    return 0


def install_claude() -> int:
    dest = Path.home() / ".claude" / "skills"
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for skill_dir in sorted(SKILLS_SRC.iterdir()):
        if skill_dir.is_dir() and (skill_dir / "SKILL.md").is_file():
            link_dir(skill_dir, dest / skill_dir.name)
            count += 1
    print(f"Claude Code skills linked ({count}): {dest}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Install contenty-studio plugin or skills")
    parser.add_argument("target", choices=["antigravity", "claude"], help="Target harness")
    args = parser.parse_args()
    if args.target == "antigravity":
        return install_antigravity()
    return install_claude()


if __name__ == "__main__":
    raise SystemExit(main())
