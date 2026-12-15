#!/usr/bin/env python3
"""factory_strategy.py — The `strategy_ok` gate: no production before the idea is packaged.

A job starts with `00-source/strategy.json`. The gate refuses to pass until the
video has a named viewer, a promise, a hook, competing title candidates, a
thumbnail idea and a description opening, and until the chosen title and hook
clear the local linters. On pass it writes the title and thumbnail text into
`07-publish/youtube/metadata.md`, so packaging has one source.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

STRATEGY_TEMPLATE: dict = {
    "_how_to": "Fill every field. Run `factory.py run <job>`; the strategy_ok gate checks this file first.",
    "viewer": "",
    "viewer_problem": "",
    "promise": "",
    "why_watch_now": "",
    "hook": "",
    "title_candidates": [],
    "title": "",
    "thumbnail_text": "",
    "thumbnail_concept": "",
    "description_opening": "",
    "payoff": "",
}
MIN_CHARS = {"viewer": 20, "viewer_problem": 20, "promise": 20, "why_watch_now": 15, "hook": 20,
             "thumbnail_concept": 20, "description_opening": 40, "payoff": 15}
MIN_TITLE_CANDIDATES = 3
MAX_THUMB_WORDS = 4
MIN_TITLE_SCORE = 60
MIN_HOOK_VERDICT = 35


def _fail(code: str, message: str) -> ValueError:
    return ValueError(f"{code}: {message}")


def check_strategy(job_dir: Path, lang: str, run_tool: Callable[..., str]) -> dict:
    """Validate strategy.json; return metrics. Raises ValueError('<CODE>: <message>') when it cannot pass."""
    path = job_dir / "00-source" / "strategy.json"
    if not path.is_file():
        raise _fail("STRATEGY_MISSING", f"{path} not found.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise _fail("STRATEGY_INVALID", f"strategy.json is not valid JSON: {exc}") from exc

    thin = [f"{k} (>= {n} chars)" for k, n in MIN_CHARS.items() if len(str(data.get(k) or "").strip()) < n]
    if thin:
        raise _fail("STRATEGY_INCOMPLETE", "Fill these fields in 00-source/strategy.json: " + ", ".join(thin))

    candidates = [str(c).strip() for c in data.get("title_candidates") or [] if str(c).strip()]
    title = str(data.get("title") or "").strip()
    if len(set(candidates)) < MIN_TITLE_CANDIDATES:
        raise _fail("TITLE_CANDIDATES_FEW", f"Write at least {MIN_TITLE_CANDIDATES} different title_candidates, then choose one as title.")
    if title not in candidates:
        raise _fail("TITLE_NOT_CHOSEN", "title must be exactly one of title_candidates.")
    thumb = str(data.get("thumbnail_text") or "").strip()
    if not 1 <= len(thumb.split()) <= MAX_THUMB_WORDS:
        raise _fail("THUMBNAIL_TEXT_LENGTH", f"thumbnail_text must be 1-{MAX_THUMB_WORDS} words.")

    lint_lang = lang if lang in ("en", "tr") else "en"
    title_report = json.loads(run_tool("yt_title_lint.py", "--lang", lint_lang, "--title", title, "--thumb", thumb, "--json"))[0]
    hook_report = json.loads(run_tool("yt_hookscore.py", "--lang", lint_lang, "--hook", str(data["hook"]).strip(), "--json"))[0]
    if title_report["score"] < MIN_TITLE_SCORE:
        issues = "; ".join(msg for _tag, msg in title_report.get("issues", []))
        raise _fail("TITLE_WEAK", f"Title scores {title_report['score']} (< {MIN_TITLE_SCORE}). {issues}")
    if hook_report["verdict"] < MIN_HOOK_VERDICT:
        weakest = min(hook_report["properties"], key=hook_report["properties"].get)
        raise _fail("HOOK_WEAK", f"Hook scores {hook_report['verdict']} (< {MIN_HOOK_VERDICT}); weakest property: {weakest}.")

    _write_packaging(job_dir / "07-publish" / "youtube" / "metadata.md", title, thumb, str(data["description_opening"]).strip())
    _write_outline(job_dir / "00-source" / "outline.md", data)
    return {"title": title, "title_score": title_report["score"], "hook_verdict": hook_report["verdict"],
            "hook_band": hook_report.get("band"), "title_candidates": len(set(candidates))}


def _write_packaging(metadata: Path, title: str, thumb: str, opening: str) -> None:
    """Put the chosen title, thumbnail text and description opening into metadata.md."""
    if not metadata.is_file():
        return
    lines = metadata.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith("- **Title:**"):
            lines[i] = f"- **Title:** {title}"
        elif line.startswith("- **Thumbnail Text:**"):
            lines[i] = f"- **Thumbnail Text:** {thumb}"
    heads = [i for i, line in enumerate(lines) if line.startswith("## Description")]
    if heads:
        start = heads[0] + 1
        end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
        if not any(line.strip() and not line.lstrip().startswith("<!--") for line in lines[start:end]):
            lines[start:end] = ["", opening, ""]  # only fills an empty section; never overwrites a written description
    metadata.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_outline(outline: Path, data: dict) -> None:
    """Seed a shooting / writing outline from the strategy. Never overwrites an existing one."""
    if outline.exists():
        return
    outline.write_text(
        f"# Outline\n\nWrite this before recording or writing narration. One beat = one idea.\n\n"
        f"- **Viewer:** {data['viewer']}\n- **Promise:** {data['promise']}\n\n"
        f"| # | Beat | What is said or shown | On screen |\n| :--- | :--- | :--- | :--- |\n"
        f"| 1 | Hook (first 10 s) | {data['hook']} | |\n"
        f"| 2 | Why it matters | {data['viewer_problem']} | |\n"
        f"| 3 | Point 1 | | |\n| 4 | Point 2 | | |\n| 5 | Point 3 | | |\n"
        f"| 6 | Payoff | {data['payoff']} | |\n| 7 | Close (no filler outro) | | |\n",
        encoding="utf-8",
    )
