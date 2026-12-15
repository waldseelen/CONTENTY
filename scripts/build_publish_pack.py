#!/usr/bin/env python3
"""build_publish_pack.py — Assemble a local-first `07-publish/` ready-to-post bundle.

Stages verified media from `05-exports/`, `03-graphics/`, and `06-metadata/` into
`07-publish/` and emits `publish-manifest.json` + `PUBLISH-PLAN.md`.
Preserves existing human-edited captions/plans unless `--force` is passed.

Usage:
  python scripts/build_publish_pack.py studio/jobs/<job_id> [--force] [--json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

PUBLISH_SUBDIRS = ("youtube", "vertical", "instagram", "x", "companion-site")

STARTER_TEXTS = {
    "youtube/metadata.md": (
        "# YouTube Metadata\n\n"
        "- **Title:** <!-- <= 60 chars desktop / hook in first 40 chars -->\n"
        "- **Thumbnail Text:** <!-- 1-3 words complementing title -->\n"
        "- **Privacy Default:** `private`\n\n"
        "## Description (First 2 Lines Above Fold)\n\n\n"
        "## Chapters\n<!-- Synced with chapters.txt -->\n"
    ),
    "instagram/caption.md": (
        "<!-- Ilk 125 karakterde kanca + somut mekanizma + tek CTA. AI-slop yasak. -->\n"
    ),
    "instagram/alt_text.json": json.dumps(
        {"slides": [{"slide": 1, "alt": ""}]},
        ensure_ascii=False,
        indent=2,
    ) + "\n",
    "x/thread.md": (
        "<!-- 1/ <= 240 karakter kanca -->\n\n---\n\n"
        "<!-- 2/ Somut kanit veya mekanizma -->\n"
    ),
}


def _copy_media(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        s_stat, d_stat = src.stat(), dst.stat()
        if s_stat.st_size == d_stat.st_size and int(s_stat.st_mtime) == int(d_stat.st_mtime):
            return f"UNCHANGED: {dst.name}"
    shutil.copy2(src, dst)
    return f"STAGED: {dst.name}"


def _write_text_safe(path: Path, content: str, force: bool, label: str) -> str:
    if path.exists() and not force:
        return f"PRESERVED: {label}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return f"WRITTEN: {label}"


def _is_vertical_name(name: str) -> bool:
    low = name.lower()
    return any(tok in low for tok in ("9x16", "short", "reel", "tiktok", "vertical"))


def _is_thumb_name(name: str) -> bool:
    low = name.lower()
    return "thumb" in low or "kapak" in low


def _is_qc_name(name: str) -> bool:
    low = name.lower()
    return low.endswith(".json") and ("qc" in low)


def _read_qc_reports(exports_dir: Path, artifacts: dict) -> tuple[str | None, str | None, bool, list[str]]:
    video_rep: Path | None = None
    social_rep: Path | None = None
    if exports_dir.is_dir():
        for jf in sorted(exports_dir.glob("*.json")):
            if not _is_qc_name(jf.name):
                continue
            low = jf.name.lower()
            if low == "qc_social.json" or ("social" in low and social_rep is None):
                social_rep = jf
            elif low == "qc_video.json" or (video_rep is None and "social" not in low):
                video_rep = jf

    needs_video = bool(artifacts.get("youtube_long") or artifacts.get("vertical_clips"))
    needs_social = bool(artifacts.get("instagram_carousels") or artifacts.get("x_posts"))

    checked: list[bool] = []
    missing_reports: list[str] = []

    def _eval_report(rep: Path | None, label: str, required: bool) -> None:
        if rep is None:
            if required:
                missing_reports.append(label)
                checked.append(False)
            return
        try:
            data = json.loads(rep.read_text(encoding="utf-8-sig"))
            checked.append(bool(data.get("passed") is True))
        except (json.JSONDecodeError, OSError):
            checked.append(False)

    _eval_report(video_rep, "qc_video.json", needs_video)
    _eval_report(social_rep, "qc_social.json", needs_social)

    if not needs_video and not needs_social and video_rep is None and social_rep is None:
        missing_reports.append("qc_report.json")

    all_passed = bool(checked) and all(checked) and not missing_reports
    v_rel = f"../05-exports/{video_rep.name}" if video_rep else None
    s_rel = f"../05-exports/{social_rep.name}" if social_rep else None
    return v_rel, s_rel, all_passed, missing_reports


def _rel(pub_dir: Path, path: Path) -> str:
    return path.relative_to(pub_dir).as_posix()


def _render_publish_plan(project: str, direction: str, status: str, artifacts: dict) -> str:
    yt = artifacts.get("youtube_long") or {}
    vclips = artifacts.get("vertical_clips", [])
    carousels = artifacts.get("instagram_carousels", [])
    x_posts = artifacts.get("x_posts", [])
    lines = [
        f"# Publish Plan — {project}",
        "",
        f"- **Direction:** `{direction}`",
        f"- **Manifest Status:** `{status}`",
        "",
        "## Staged Artifacts Checklist",
        f"- [ ] **YouTube (16:9, private draft first):** {yt.get('video') or 'pending'}",
        f"- [ ] **Vertical (9:16 Shorts/Reels/TikTok):** {len(vclips)} clip(s)",
        f"- [ ] **Instagram Carousel (4:5):** {len(carousels)} set(s)",
        f"- [ ] **X Thread / Cards:** {len(x_posts)} package(s)",
        "",
        "## Director Gate",
        "- [ ] `qc_gate.py` passed (`-14/-16 LUFS`, `<= -1.0 dBTP`, contact sheet inspected)",
        "- [ ] Text copy reviewed against `06-metadata/voice-dna.md` & `06-metadata/anti-slop.json`",
        "- [ ] Human Director approved final publish / scheduling",
    ]
    return "\n".join(lines) + "\n"


def _build_artifacts(pub_dir: Path) -> dict:
    yt_dir = pub_dir / "youtube"
    yt_videos = sorted(yt_dir.glob("*.mp4"), key=lambda p: p.name != "final.mp4")  # master first: clip outputs share this folder
    yt_srts = sorted(yt_dir.glob("*.srt"))
    yt_thumbs = sorted(list(yt_dir.glob("*.jpg")) + list(yt_dir.glob("*.png")))
    chapters_p = yt_dir / "chapters.txt"
    meta_p = yt_dir / "metadata.md"
    youtube_long = None
    if yt_videos or yt_srts or yt_thumbs:
        youtube_long = {
            "status": "ready" if yt_videos else "partial",
            "video": _rel(pub_dir, yt_videos[0]) if yt_videos else None,
            "captions_srt": _rel(pub_dir, yt_srts[0]) if yt_srts else None,
            "chapters": _rel(pub_dir, chapters_p) if chapters_p.is_file() else None,
            "thumbnails": [_rel(pub_dir, p) for p in yt_thumbs],
            "metadata": _rel(pub_dir, meta_p) if meta_p.is_file() else None,
            "privacy_default": "private",
        }

    vert_dir = pub_dir / "vertical"
    vertical_clips = []
    for mp4 in sorted(vert_dir.glob("*.mp4")):
        ass = mp4.with_suffix(".ass")
        vertical_clips.append({
            "id": mp4.stem,
            "platforms": ["youtube_shorts", "instagram_reels", "tiktok"],
            "video": _rel(pub_dir, mp4),
            "ass_subtitles": _rel(pub_dir, ass) if ass.is_file() else None,
            "status": "ready",
        })

    ig_dir = pub_dir / "instagram"
    instagram_carousels = []
    for sub in sorted(ig_dir.iterdir()):
        if not sub.is_dir():
            continue
        slides = sorted(p for p in sub.glob("*.png") if "contact_sheet" not in p.name.lower())
        if not slides:
            continue
        cs = sub / "contact_sheet.png"
        cap = sub / "caption.md" if (sub / "caption.md").is_file() else ig_dir / "caption.md"
        alt = sub / "alt_text.json" if (sub / "alt_text.json").is_file() else ig_dir / "alt_text.json"
        instagram_carousels.append({
            "id": sub.name,
            "aspect": "4:5",
            "slides": [_rel(pub_dir, p) for p in slides],
            "contact_sheet": _rel(pub_dir, cs) if cs.is_file() else None,
            "caption_file": _rel(pub_dir, cap) if cap.is_file() else None,
            "alt_text_file": _rel(pub_dir, alt) if alt.is_file() else None,
            "status": "ready",
        })

    x_dir = pub_dir / "x"
    x_posts = []
    thread_p = x_dir / "thread.md"
    cards = sorted((x_dir / "cards").glob("*.png")) if (x_dir / "cards").is_dir() else []
    has_thread_body = False
    if thread_p.is_file():
        stripped = re.sub(r"<!--.*?-->", "", thread_p.read_text(encoding="utf-8", errors="replace"), flags=re.DOTALL)
        stripped = re.sub(r"(?m)^\s*---\s*$", "", stripped).strip()
        has_thread_body = bool(stripped)
    if has_thread_body or cards:
        x_posts.append({
            "id": "thread-01",
            "type": "thread",
            "markdown": _rel(pub_dir, thread_p) if has_thread_body else None,
            "cards": [_rel(pub_dir, p) for p in cards],
            "status": "ready",
        })

    site_idx = pub_dir / "companion-site" / "index.html"
    return {
        "youtube_long": youtube_long,
        "vertical_clips": vertical_clips,
        "instagram_carousels": instagram_carousels,
        "x_posts": x_posts,
        "companion_site": _rel(pub_dir, site_idx) if site_idx.is_file() else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build local-first 07-publish bundle & manifest")
    parser.add_argument("job_dir", type=Path, help="Project job directory (contains 05-exports/, 06-metadata/)")
    parser.add_argument("--force", action="store_true", help="Overwrite human-edited markdown/caption files")
    parser.add_argument("--json", action="store_true", help="Print manifest + action log as JSON")
    args = parser.parse_args()

    job_dir = args.job_dir.resolve()
    if not job_dir.is_dir():
        print(f"HATA: Proje dizini bulunamadi: {job_dir}", file=sys.stderr)
        return 2

    pub_dir = job_dir / "07-publish"
    for sub in PUBLISH_SUBDIRS:
        (pub_dir / sub).mkdir(parents=True, exist_ok=True)
    (pub_dir / "x" / "cards").mkdir(parents=True, exist_ok=True)

    actions: list[str] = []
    exports_dir = job_dir / "05-exports"
    graphics_dir = job_dir / "03-graphics"
    meta_dir = job_dir / "06-metadata"

    if exports_dir.is_dir():
        for f in sorted(exports_dir.iterdir()):
            if not f.is_file():
                continue
            ext = f.suffix.lower()
            if ext == ".mp4":
                target = (pub_dir / "vertical" / f.name) if _is_vertical_name(f.name) else (pub_dir / "youtube" / f.name)
                actions.append(_copy_media(f, target))
            elif ext == ".ass":
                actions.append(_copy_media(f, pub_dir / "vertical" / f.name))
            elif ext == ".srt":
                actions.append(_copy_media(f, pub_dir / "youtube" / f.name))
            elif ext in (".jpg", ".jpeg", ".png") and _is_thumb_name(f.name):
                actions.append(_copy_media(f, pub_dir / "youtube" / f.name))

    if graphics_dir.is_dir():
        for sub in sorted(graphics_dir.iterdir()):
            if sub.is_dir() and "carousel" in sub.name.lower():
                for fname in sorted(list(sub.glob("*.png")) + list(sub.glob("render_report.json")) + list(sub.glob("alt_text.json"))):
                    actions.append(_copy_media(fname, pub_dir / "instagram" / sub.name / fname.name))
            elif sub.is_dir() and sub.name.lower() in ("x_cards", "x-cards", "cards"):
                for png in sorted(sub.glob("*.png")):
                    actions.append(_copy_media(png, pub_dir / "x" / "cards" / png.name))
        for png in sorted(graphics_dir.glob("*card*.png")):
            actions.append(_copy_media(png, pub_dir / "x" / "cards" / png.name))
        for img in sorted(list(graphics_dir.glob("thumb*.png")) + list(graphics_dir.glob("thumb*.jpg"))):
            actions.append(_copy_media(img, pub_dir / "youtube" / img.name))

    meta_chapters = meta_dir / "chapters.txt"
    if meta_chapters.is_file():
        actions.append(_write_text_safe(pub_dir / "youtube" / "chapters.txt", meta_chapters.read_text(encoding="utf-8"), args.force, "youtube/chapters.txt"))

    for rel_path, default_text in STARTER_TEXTS.items():
        actions.append(_write_text_safe(pub_dir / rel_path, default_text, args.force, rel_path))

    manifest_path = pub_dir / "publish-manifest.json"
    existing: dict = {}
    if manifest_path.is_file():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            existing = {}

    artifacts = _build_artifacts(pub_dir)
    h = hashlib.sha256()
    for p in sorted(pub_dir.rglob("*")):
        if p.is_file() and p.name not in ("publish-manifest.json", "PUBLISH-PLAN.md"):
            st = p.stat()
            h.update(f"{p.relative_to(pub_dir).as_posix()}:{st.st_size}:{int(st.st_mtime)}|".encode("utf-8"))
    artifacts_digest = h.hexdigest()

    v_rep, s_rep, all_passed, missing_reports = _read_qc_reports(exports_dir, artifacts)
    prev_digest = existing.get("qc_summary", {}).get("artifacts_digest")
    director_approved = bool(existing.get("qc_summary", {}).get("director_approved", False))
    if prev_digest and prev_digest != artifacts_digest:
        director_approved = False
    status = "approved" if (all_passed and director_approved) else ("ready_for_director" if all_passed else "staged_pending_qc")
    project_name = existing.get("project") or job_dir.name
    direction = existing.get("direction") or "top-down"
    fmt = existing.get("format") or "youtube"

    actions.append(
        _write_text_safe(
            pub_dir / "PUBLISH-PLAN.md",
            _render_publish_plan(project_name, direction, status, artifacts),
            args.force,
            "PUBLISH-PLAN.md",
        )
    )

    manifest = {
        "schema_version": "1.0.0",
        "project": project_name,
        "format": fmt,
        "direction": direction,
        "channel_profile_ref": "../06-metadata/voice-dna.md",
        "created_at": existing.get("created_at") or dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "updated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": status,
        "qc_summary": {
            "video_qc_report": v_rep,
            "social_qc_report": s_rep,
            "missing_reports": missing_reports,
            "artifacts_digest": artifacts_digest,
            "all_gates_passed": all_passed,
            "director_approved": director_approved,
        },
        "artifacts": artifacts,
        "adapters": existing.get("adapters") or {
            "youtube_api": {"enabled": False, "mode": "private_draft"},
            "postiz": {"enabled": False, "mode": "draft"},
            "instagram_mcp": {"enabled": False, "mode": "manual_pack"},
            "x_mcp": {"enabled": False, "mode": "manual_pack"},
        },
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps({"manifest": manifest, "actions": actions}, ensure_ascii=False, indent=2))
    else:
        print(f"Publish bundle hazir: {pub_dir} (status={status}, qc_passed={all_passed})")
        for act in actions:
            print(f"  - {act}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
