#!/usr/bin/env python3
"""init_project.py — Initialize a ContentY bidirectional COPE production workspace.

Creates local job folders (`00-source/` .. `06-metadata/` .. `07-publish/`) and copies
editable templates without overwriting existing work unless `--force` is passed.

Usage:
  python scripts/init_project.py my-episode --format faceless --channel studio/<id>/channel.json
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

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_strategy import STRATEGY_TEMPLATE
from studio import jobs_root

CREATIVE_DIRECTION_TEMPLATE = """# Creative Direction — {title}

- **Format:** {fmt}
- **COPE Yönü:** {direction} (`top-down`: uzun -> atomize | `bottom-up`: not/thread/short -> uzun)
- **Tek Cümlelik Vaat:** <!-- İzleyici/okuyucu bu içerikten tek cümlede ne alacak? -->
- **Hedef Kitle / Ton:** <!-- `06-metadata/voice-dna.md` ile tutarlı olmalı -->

## Bölüm Eğrisi
| Zaman | Bölüm | Amaç (Hook / Problem / Kanıt / Karşı Tez / Kapanış) | Görsel Rolü | Ses / Müzik |
| :--- | :--- | :--- | :--- | :--- |
| 00:00 | Giriş / Hook | | | |

## Haklar ve Kaynaklar
- B-roll / görsel atıfları `06-metadata/sources.json` içine yazılır.
"""

SOURCE_BRIEF_TEMPLATE = """# Source Brief — {title}

- **Direction:** {direction}
- **Format:** {fmt}

## 1. Raw Notes / Thesis Seed (Bottom-Up)
<!-- Ham fikir notlarını, ana iddiayı ve kanıt maddelerini buraya yaz. -->

## 2. Validated Thread / Short Hook Seed
<!-- Tutmuş X thread'i, yüksek skorlu kanca (`H1/H2/H3`) veya referans URL'leri ekle. -->

## 3. Target Expansion Plan
- **Hedef Uzun Video Açısı:**
- **Karşı Tez / Gerilim:**
- **Eşlikçi Çıktılar:** [ ] 16:9 YouTube  [ ] 9:16 Dikey  [ ] 4:5 Carousel  [ ] X Thread
"""


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-").lower()
    if not slug:
        raise ValueError(f"Gecersiz proje adi: {name!r}")
    return slug


def copy_if_missing(src: Path, dst: Path, force: bool) -> str:
    if not src.is_file():
        return f"SKIP (missing src): {src}"
    if dst.exists() and not force:
        return f"KEEP: {dst.name}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return f"COPY: {dst.name}"


def write_if_missing(dst: Path, content: str, force: bool, label: str) -> str:
    if dst.exists() and not force:
        return f"KEEP: {label}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8")
    return f"WRITE: {label}"


def initial_manifest(slug: str, fmt: str, direction: str) -> dict:
    return {
        "schema_version": "1.0.0",
        "project": slug,
        "format": fmt,
        "direction": direction,
        "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "draft",
        "qc_summary": {
            "video_qc_report": None,
            "social_qc_report": None,
            "all_gates_passed": False,
            "director_approved": False,
        },
        "artifacts": {
            "youtube_long": None,
            "vertical_clips": [],
            "instagram_carousels": [],
            "x_posts": [],
            "companion_site": None,
        },
        "adapters": {
            "youtube_api": {"enabled": False, "mode": "private_draft"},
            "postiz": {"enabled": False, "mode": "draft"},
            "instagram_mcp": {"enabled": False, "mode": "manual_pack"},
            "x_mcp": {"enabled": False, "mode": "manual_pack"},
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize a ContentY COPE project workspace")
    parser.add_argument("name", help="Proje adi / slug (orn. yapay-zeka-bolum-01)")
    parser.add_argument(
        "--format",
        choices=["faceless", "recorded", "youtube", "shorts", "podcast", "stream", "cope", "carousel", "thread"],
        default="faceless",
        help="Uretim formati",
    )
    parser.add_argument(
        "--direction",
        choices=["top-down", "bottom-up"],
        default="top-down",
        help="COPE akis yonu (default: top-down)",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=None,
        help="Proje kok dizini (varsayilan: $STUDIO_JOBS veya <studio>/jobs)",
    )
    parser.add_argument("--topic", default=None, help="Human-readable topic stored in state.json")
    parser.add_argument("--channel", type=Path, default=None, help="Optional locked channel.json path")
    parser.add_argument("--force", action="store_true", help="Mevcut sablon dosyalarini ez")
    args = parser.parse_args()

    try:
        slug = slugify(args.name)
    except ValueError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2

    base_dir = args.base or jobs_root()
    job_dir = base_dir / slug

    subdirs = [
        "00-source",
        "01-raw",
        "02-cut",
        "03-graphics",
        "04-audio",
        "05-exports",
        "06-metadata",
        "07-publish",
        "07-publish/youtube",
        "07-publish/vertical",
        "07-publish/instagram",
        "07-publish/x",
        "07-publish/companion-site",
        "receipts",
    ]
    for sub in subdirs:
        (job_dir / sub).mkdir(parents=True, exist_ok=True)

    meta = job_dir / "06-metadata"
    results: list[str] = []

    copies = [
        (REPO_ROOT / "brand" / "caption-corrections.example.json", meta / "caption-corrections.json"),
        (REPO_ROOT / "brand" / "voice-dna.template.md", meta / "voice-dna.md"),
        (REPO_ROOT / "brand" / "anti-slop.json", meta / "anti-slop.json"),
    ]
    for src, dst in copies:
        results.append(copy_if_missing(src, dst, args.force))

    results.append(
        write_if_missing(
            meta / "creative_direction.md",
            CREATIVE_DIRECTION_TEMPLATE.format(title=args.name, fmt=args.format, direction=args.direction),
            args.force,
            "creative_direction.md",
        )
    )
    results.append(
        write_if_missing(
            job_dir / "00-source" / "strategy.json",
            json.dumps(STRATEGY_TEMPLATE, ensure_ascii=False, indent=2) + "\n",
            args.force,
            "00-source/strategy.json",
        )
    )
    results.append(
        write_if_missing(
            meta / "sources.json",
            json.dumps({"project": slug, "sources": []}, indent=2) + "\n",
            args.force,
            "sources.json",
        )
    )
    results.append(
        write_if_missing(
            job_dir / "00-source" / "source-brief.md",
            SOURCE_BRIEF_TEMPLATE.format(title=args.name, fmt=args.format, direction=args.direction),
            args.force,
            "00-source/source-brief.md",
        )
    )
    results.append(
        write_if_missing(
            job_dir / "07-publish" / "publish-manifest.json",
            json.dumps(initial_manifest(slug, args.format, args.direction), ensure_ascii=False, indent=2) + "\n",
            args.force,
            "07-publish/publish-manifest.json",
        )
    )

    channel_id: str | None = None
    channel_sha: str | None = None
    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            print(f"ERROR [CHANNEL_NOT_FOUND]: {ch_path}", file=sys.stderr)
            return 2
        try:
            channel_id = json.loads(ch_path.read_text(encoding="utf-8-sig")).get("channel_id")
        except (json.JSONDecodeError, OSError) as exc:
            print(f"ERROR [CHANNEL_INVALID_JSON]: {exc}", file=sys.stderr)
            return 2
        channel_sha = hashlib.sha256(ch_path.read_bytes()).hexdigest()
    state_payload = {
        "schema_version": "1.0.0",
        "job_id": slug,
        "channel_id": channel_id,
        "channel_lock_sha256": channel_sha,
        "format": args.format,
        "topic": args.topic,
        "current_stage": "draft",
        "stages": {},
    }
    results.append(
        write_if_missing(job_dir / "state.json", json.dumps(state_payload, ensure_ascii=False, indent=2) + "\n", args.force, "state.json")
    )

    print(f"Project ready: {job_dir} (format={args.format}, direction={args.direction})")
    for line in results:
        print(f"  - {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
