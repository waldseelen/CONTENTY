#!/usr/bin/env python3
"""social_qc.py — Fail-closed multi-platform social & visual QC gate.

Checks:
  1. publish-manifest.json declared artifact paths exist on disk
  2. X threads (<=280 chars with t.co=23) & X cards (16:9 >=1200w PNG, <=5MB)
  3. Instagram 4:5 carousels (1080x1350 PNG, 2..20 slides, render_report overflow, alt_text.json, caption <=2200)
  4. Anti-slop banlist (TR & EN) across publish markdown/text
  5. UTF-8 mojibake & caption-corrections residual errors

Usage:
  python scripts/social_qc.py <publish_dir_or_job_dir> [--anti-slop <json>] [--corrections <json>] [--out-report <json>] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import yt_title_lint
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
URL_RE = re.compile(r"https?://\S+")
HASHTAG_RE = re.compile(r"(?<!\w)#[^\s#]+")
MOJIBAKE_TOKENS = ("Ã¶", "Ã¼", "Ã§", "ÄŸ", "ÅŸ", "Ä±", "Ã–", "Ãœ", "Ã‡", "\ufffd")


def _tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _strip_comments(text: str) -> str:
    return COMMENT_RE.sub("", text).strip()


def _png_info(path: Path) -> tuple[int, int, int] | None:
    data = path.read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h, len(data)


def _load_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _resolve_dirs(target: Path) -> tuple[Path, Path]:
    if (target / "07-publish").is_dir():
        return target / "07-publish", target / "06-metadata"
    return target, target.parent / "06-metadata"


def _iter_declared_paths(artifacts: dict) -> list[str]:
    paths: list[str] = []
    yt = artifacts.get("youtube_long")
    if isinstance(yt, dict):
        for k in ("video", "captions_srt", "chapters", "metadata"):
            if yt.get(k):
                paths.append(str(yt[k]))
        for t in yt.get("thumbnails") or []:
            paths.append(str(t))
    for v in artifacts.get("vertical_clips") or []:
        for k in ("video", "ass_subtitles"):
            if v.get(k):
                paths.append(str(v[k]))
    for c in artifacts.get("instagram_carousels") or []:
        for s in c.get("slides") or []:
            paths.append(str(s))
        for k in ("contact_sheet", "caption_file", "alt_text_file"):
            if c.get(k):
                paths.append(str(c[k]))
    for x in artifacts.get("x_posts") or []:
        if x.get("markdown"):
            paths.append(str(x["markdown"]))
        for card in x.get("cards") or []:
            paths.append(str(card))
    if artifacts.get("companion_site"):
        paths.append(str(artifacts["companion_site"]))
    return paths


def check_manifest(pub_dir: Path, failures: list[str]) -> dict:
    manifest_path = pub_dir / "publish-manifest.json"
    if not manifest_path.is_file():
        return {"present": False, "checked_paths": 0}
    try:
        data = _load_json(manifest_path) or {}
    except json.JSONDecodeError as exc:
        failures.append(f"publish-manifest.json gecersiz JSON: {exc}")
        return {"present": True, "checked_paths": 0}
    declared = _iter_declared_paths(data.get("artifacts") or {})
    if not declared:
        failures.append("[EMPTY_PACK] publish-manifest.json hicbir artifact bildirmiyor; yayinlanacak bir sey yok.")
    for rel in declared:
        if not (pub_dir / rel).exists():
            failures.append(f"Manifest dosyasi eksik: {rel}")
    return {"present": True, "checked_paths": len(declared)}


def check_x(pub_dir: Path, failures: list[str]) -> dict:
    thread_path = pub_dir / "x" / "thread.md"
    post_lengths: list[int] = []
    if thread_path.is_file():
        clean = _strip_comments(thread_path.read_text(encoding="utf-8-sig", errors="replace"))
        if clean:
            posts = [p.strip() for p in re.split(r"\n\s*---\s*\n", clean) if p.strip()]
            for idx, post in enumerate(posts, start=1):
                eff = len(URL_RE.sub("x" * 23, post))
                post_lengths.append(eff)
                if eff > 280:
                    failures.append(f"X post #{idx} 280 karakteri asti ({eff} krk)")

    cards_dir = pub_dir / "x" / "cards"
    card_count = 0
    if cards_dir.is_dir():
        for png in sorted(cards_dir.glob("*.png")):
            if png.name.lower() == "contact_sheet.png":
                continue
            card_count += 1
            info = _png_info(png)
            if not info:
                failures.append(f"X karti gecersiz PNG: {png.name}")
                continue
            w, h, nbytes = info
            if w < 1200 or abs((w / max(h, 1)) - (16 / 9)) > 0.05:
                failures.append(f"X karti 16:9 (>=1200w) degil: {png.name} ({w}x{h})")
            if nbytes > 5 * 1024 * 1024:
                failures.append(f"X karti 5 MB sinirini asti: {png.name} ({nbytes} B)")
    return {"posts": len(post_lengths), "max_post_chars": max(post_lengths, default=0), "cards": card_count}


def check_instagram(pub_dir: Path, failures: list[str]) -> dict:
    ig_dir = pub_dir / "instagram"
    carousel_count = 0
    if ig_dir.is_dir():
        dirs = [d for d in sorted(ig_dir.iterdir()) if d.is_dir()]
        for cdir in dirs:
            slides = sorted(p for p in cdir.glob("*.png") if p.name.lower() != "contact_sheet.png")
            if not slides and not (cdir / "render_report.json").is_file():
                continue
            carousel_count += 1
            if not (2 <= len(slides) <= 20):
                failures.append(f"IG carousel '{cdir.name}' slayt sayisi 2..20 disinda: {len(slides)}")
            for png in slides:
                info = _png_info(png)
                if not info:
                    failures.append(f"IG slayt gecersiz PNG: {cdir.name}/{png.name}")
                    continue
                w, h, nbytes = info
                if (w, h) != (1080, 1350):
                    failures.append(f"IG slayt 1080x1350 (4:5) degil: {cdir.name}/{png.name} ({w}x{h})")
                if nbytes < 10_000:
                    failures.append(f"IG slayt bos/cok kucuk: {cdir.name}/{png.name} ({nbytes} B)")

            rep_path = cdir / "render_report.json"
            if not rep_path.is_file():
                failures.append(f"IG render_report.json eksik ({cdir.name})")
            else:
                rep = _load_json(rep_path) or {}
                if not rep.get("passed"):
                    errs = [e for s in rep.get("slides", []) for e in s.get("errors", [])]
                    failures.append(f"IG render_report FAIL ({cdir.name}): {errs[:3] or ['render gate failed']}")

            alt_path = cdir / "alt_text.json" if (cdir / "alt_text.json").is_file() else ig_dir / "alt_text.json"
            alt_data = _load_json(alt_path)
            if not alt_data or not isinstance(alt_data.get("slides"), list):
                failures.append(f"IG alt_text.json eksik veya gecersiz ({cdir.name})")
            else:
                alt_map = {int(item.get("slide", 0)): str(item.get("alt", "")).strip() for item in alt_data["slides"] if isinstance(item, dict)}
                missing_alts = [idx for idx in range(1, len(slides) + 1) if not alt_map.get(idx)]
                if missing_alts:
                    failures.append(f"IG alt_text eksik slaytlar ({cdir.name}): {missing_alts}")

    cap_path = ig_dir / "caption.md"
    cap_len, hash_count = 0, 0
    if cap_path.is_file():
        cap_text = _strip_comments(cap_path.read_text(encoding="utf-8-sig", errors="replace"))
        cap_len = len(cap_text)
        hash_count = len(HASHTAG_RE.findall(cap_text))
        if cap_len > 2200:
            failures.append(f"IG caption 2200 karakteri asti ({cap_len} krk)")
        if hash_count > 10:
            failures.append(f"IG hashtag sayisi 10'u asti ({hash_count})")
    return {"carousels": carousel_count, "caption_chars": cap_len, "hashtags": hash_count}


def _compile_ban_patterns(anti_slop: dict) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    phrases = list(anti_slop.get("banned_phrases_tr", [])) + list(anti_slop.get("banned_phrases_en", []))
    for phrase in phrases:
        low = _tr_lower(str(phrase).strip())
        if not low:
            continue
        esc = re.escape(low).replace(r"\.\.\.", r".{0,40}?")
        patterns.append((phrase, re.compile(rf"(?<!\w){esc}(?!\w)", re.UNICODE)))
    return patterns


def check_text_hygiene(pub_dir: Path, meta_dir: Path, anti_slop_arg: Path | None, corr_arg: Path | None, failures: list[str]) -> dict:
    anti_path = anti_slop_arg or (meta_dir / "anti-slop.json" if (meta_dir / "anti-slop.json").is_file() else REPO_ROOT / "brand" / "anti-slop.json")
    anti_slop = _load_json(anti_path) or {}
    ban_patterns = _compile_ban_patterns(anti_slop)

    corr_path = corr_arg or (meta_dir / "caption-corrections.json" if (meta_dir / "caption-corrections.json").is_file() else None)
    corr_data = (_load_json(corr_path) if corr_path else None) or {}
    wrong_terms = [str(k).strip() for k in corr_data.get("replace", {}) if str(k).strip()]

    candidates = [
        pub_dir / "youtube" / "metadata.md",
        pub_dir / "instagram" / "caption.md",
        pub_dir / "x" / "thread.md",
        pub_dir / "instagram" / "alt_text.json",
    ]
    candidates.extend(sorted((pub_dir / "instagram").glob("*/alt_text.json")) if (pub_dir / "instagram").is_dir() else [])

    scanned = 0
    slop_hits = 0
    for fpath in candidates:
        if not fpath.is_file():
            continue
        scanned += 1
        raw = fpath.read_text(encoding="utf-8-sig", errors="replace")
        body = _strip_comments(raw) if fpath.suffix == ".md" else raw
        if not body:
            continue
        rel = fpath.relative_to(pub_dir).as_posix()
        for tok in MOJIBAKE_TOKENS:
            if tok in body:
                failures.append(f"UTF-8 mojibake tespit edildi ({rel}): {tok!r}")
                break
        low = _tr_lower(body)
        for label, pat in ban_patterns:
            if pat.search(low):
                slop_hits += 1
                failures.append(f"Anti-slop yasak ifade ({rel}): {label!r}")
        for wrong in wrong_terms:
            if re.search(rf"(?<!\w){re.escape(_tr_lower(wrong))}(?!\w)", low):
                failures.append(f"Duzeltilmemis ASR terimi ({rel}): {wrong!r}")
    return {"files_scanned": scanned, "slop_hits": slop_hits}


def check_youtube_metadata(pub_dir: Path, failures: list[str]) -> dict:
    meta_path = pub_dir / "youtube" / "metadata.md"
    if not meta_path.is_file():
        return {"present": False}
    clean = _strip_comments(meta_path.read_text(encoding="utf-8-sig", errors="replace"))
    m_title = re.search(r"\*\*Title:\*\*[ \t]*([^\r\n]+)", clean)
    m_thumb = re.search(r"\*\*Thumbnail Text:\*\*[ \t]*([^\r\n]+)", clean)
    title = m_title.group(1).strip() if m_title else ""
    thumb = m_thumb.group(1).strip() if m_thumb else None
    if not title:
        if any((pub_dir / "youtube").glob("*.mp4")):
            failures.append("[TITLE_MISSING] youtube/metadata.md icinde `**Title:**` bos; video basliksiz yuklenemez.")
        return {"present": True, "checked": False}
    res = yt_title_lint.check(title, thumb)
    for key, msg in res["issues"]:
        if key == "duplicate":
            failures.append(f"[TITLE_THUMB_DUPLICATE] {msg}")
        elif key == "length" and res["chars"] > yt_title_lint.HARD:
            failures.append(f"[TITLE_TOO_LONG] {msg}")
    return {"present": True, "checked": True, "score": res["score"], "chars": res["chars"], "lang": res["lang"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="ContentY multi-platform social & visual QC gate")
    parser.add_argument("target", type=Path, help="07-publish directory or parent project directory")
    parser.add_argument("--anti-slop", type=Path, default=None, help="Override anti-slop.json path")
    parser.add_argument("--corrections", type=Path, default=None, help="Override caption-corrections.json path")
    parser.add_argument("--out-report", type=Path, default=None, help="Write JSON report to file")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    target = args.target.resolve()
    if not target.is_dir():
        msg = {"passed": False, "error": {"code": "DIR_NOT_FOUND", "message": f"Dizin bulunamadi: {target}"}}
        print(json.dumps(msg, ensure_ascii=False) if args.json else f"HATA: {msg['error']['message']}", file=sys.stderr)
        return 2

    pub_dir, meta_dir = _resolve_dirs(target)
    if not pub_dir.is_dir():
        msg = {"passed": False, "error": {"code": "PUBLISH_DIR_MISSING", "message": f"07-publish bulunamadi: {pub_dir}"}}
        print(json.dumps(msg, ensure_ascii=False) if args.json else f"HATA: {msg['error']['message']}", file=sys.stderr)
        return 2

    failures: list[str] = []
    manifest_info = check_manifest(pub_dir, failures)
    x_info = check_x(pub_dir, failures)
    ig_info = check_instagram(pub_dir, failures)
    yt_info = check_youtube_metadata(pub_dir, failures)
    text_info = check_text_hygiene(pub_dir, meta_dir, args.anti_slop, args.corrections, failures)

    passed = len(failures) == 0
    payload = {
        "passed": passed,
        "publish_dir": str(pub_dir),
        "checks": {
            "manifest": manifest_info,
            "x": x_info,
            "instagram": ig_info,
            "youtube_metadata": yt_info,
            "text_hygiene": text_info,
        },
        "failures": failures,
    }

    if args.out_report is not None:
        args.out_report.parent.mkdir(parents=True, exist_ok=True)
        args.out_report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[SOCIAL QC {'PASS' if passed else 'FAIL'}] {pub_dir}")
        for err in failures:
            print(f"  FAIL: {err}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
