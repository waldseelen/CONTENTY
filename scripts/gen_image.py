#!/usr/bin/env python3
"""gen_image.py — Text-free base image generator/fetcher for channel branding & thumbnails.

Prevents LLMs from drawing clipart with Python PIL or raw SVG. Supports:
  - gemini (GEMINI_API_KEY -> Imagen 3 REST API)
  - pexels (PEXELS_API_KEY -> CC0/Pexels high-res photo + optional sources-log attribution)
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BANS = "NO TEXT, NO LETTERS, NO WORDS, NO WATERMARK, NO NEON GLOW, NO PURPLE GRADIENT, NO CLIPART"
ASPECT_BY_ASSET = {"profile": "1:1", "banner": "16:9", "thumbnail": "16:9"}


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _build_prompt(subject: str, asset: str, brand: dict) -> str:
    style = str(brand.get("image_style") or "editorial studio photography, high contrast, crisp focus").strip()
    bans = brand.get("banned_visuals")
    ban_str = ", ".join(str(b) for b in bans) if isinstance(bans, list) and bans else DEFAULT_BANS
    comp = (
        "centered iconic subject inside circular safe zone, clean dark background"
        if asset == "profile"
        else ("wide panoramic minimalist composition with clear center band" if asset == "banner" else "strong single focal subject on right side, clean dark negative space on left for typography")
    )
    return f"{subject.strip()}, {style}, {comp}, Clean editorial composition, {DEFAULT_BANS}, {ban_str}."


def _req_json(url: str, headers: dict[str, str], body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Network error ({url}): {exc}") from exc


def _generate_gemini(prompt: str, aspect: str, api_key: str, out_path: Path) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={api_key}"
    resp = _req_json(
        url,
        {"Content-Type": "application/json"},
        {"instances": [{"prompt": prompt}], "parameters": {"sampleCount": 1, "aspectRatio": aspect}},
    )
    preds = resp.get("predictions") or []
    b64 = preds[0].get("bytesBase64Encoded") if preds else None
    if not b64:
        raise RuntimeError("Gemini Imagen returned no image bytes.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(b64))
    return {"provider": "gemini", "bytes": out_path.stat().st_size}


def _fetch_pexels(query: str, aspect: str, api_key: str, out_path: Path, sources_log: Path | None) -> dict:
    orient = "square" if aspect == "1:1" else "landscape"
    qs = urllib.parse.urlencode({"query": query, "orientation": orient, "per_page": 3})
    resp = _req_json(f"https://api.pexels.com/v1/search?{qs}", {"Authorization": api_key})
    photos = resp.get("photos") or []
    if not photos:
        raise RuntimeError(f"Pexels returned 0 photos for query: {query}")
    photo = photos[0]
    img_url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("original")
    if not img_url:
        raise RuntimeError("Pexels photo missing download URL.")
    req = urllib.request.Request(img_url, headers={"User-Agent": "CONTENTY-BrandKit/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(r.read())
    if sources_log is not None:
        existing = _load_json(sources_log) if sources_log.is_file() else {"sources": []}
        existing.setdefault("sources", []).append({
            "provider": "pexels",
            "id": photo.get("id"),
            "photographer": photo.get("photographer"),
            "url": photo.get("url"),
            "file": str(out_path),
            "fetched_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        sources_log.parent.mkdir(parents=True, exist_ok=True)
        sources_log.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"provider": "pexels", "photo_id": photo.get("id"), "bytes": out_path.stat().st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY Text-Free Base Image Generator / Fetcher")
    parser.add_argument("--asset", choices=["profile", "banner", "thumbnail"], required=True)
    parser.add_argument("--subject", required=True, help="Visual subject (no text instructions)")
    parser.add_argument("--out", type=Path, required=True, help="Output PNG/JPG path")
    parser.add_argument("--channel", type=Path, default=None, help="Optional channel.json with visual_brand")
    parser.add_argument("--provider", choices=["auto", "gemini", "pexels"], default="auto")
    parser.add_argument("--aspect", choices=["1:1", "16:9"], default=None)
    parser.add_argument("--sources-log", type=Path, default=None, help="Optional sources.json log path")
    parser.add_argument("--dry-run", action="store_true", help="Resolve prompt/provider without network calls")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    if not args.subject.strip():
        print("ERROR [EMPTY_SUBJECT]: --subject cannot be empty.", file=sys.stderr)
        return 2

    brand: dict = {}
    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            print(f"ERROR [CHANNEL_NOT_FOUND]: {ch_path}", file=sys.stderr)
            return 2
        ch_data = _load_json(ch_path)
        brand = ch_data.get("visual_brand") or {}

    aspect = args.aspect or ASPECT_BY_ASSET[args.asset]
    prompt = _build_prompt(args.subject, args.asset, brand)
    gem_key = os.environ.get("GEMINI_API_KEY", "").strip()
    pex_key = os.environ.get("PEXELS_API_KEY", "").strip()
    configured = [p for p, k in (("gemini", gem_key), ("pexels", pex_key)) if k]

    if args.dry_run:
        payload = {
            "dry_run": True,
            "passed": True,
            "asset": args.asset,
            "aspect": aspect,
            "out": str(args.out),
            "prompt": prompt,
            "configured_providers": configured,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[GEN_IMAGE DRY_RUN] {args.asset} ({aspect}): {prompt}")
        return 0

    chosen = args.provider
    if chosen == "auto":
        chosen = "gemini" if gem_key else ("pexels" if pex_key else "")
    if not chosen or (chosen == "gemini" and not gem_key) or (chosen == "pexels" and not pex_key):
        print("ERROR [NO_IMAGE_API_KEY]: Set GEMINI_API_KEY or PEXELS_API_KEY (or supply --bg photo to render_brand_kit.mjs).", file=sys.stderr)
        return 2

    try:
        res = (
            _generate_gemini(prompt, aspect, gem_key, args.out.resolve())
            if chosen == "gemini"
            else _fetch_pexels(args.subject, aspect, pex_key, args.out.resolve(), args.sources_log)
        )
        payload = {"passed": True, "asset": args.asset, "aspect": aspect, "out": str(args.out.resolve()), **res}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[GEN_IMAGE OK] {chosen} -> {args.out}")
        return 0
    except RuntimeError as exc:
        print(f"ERROR [IMAGE_GEN_FAILED]: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
