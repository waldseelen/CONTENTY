---
name: thumbnail-factory
description: >-
  Generate anti-slop YouTube thumbnails (1280x720), channel profile icons (800x800),
  and channel banners (2560x1440) using the 2-stage hybrid pipeline: text-free base
  image (`scripts/gen_image.py`) + HTML/CSS Playwright compositor (`scripts/render_brand_kit.mjs`).
---

# Thumbnail & Channel Brand Factory

Produces high-CTR YouTube thumbnails (`1280x720 <2MB`), circular-safe profile photos (`800x800`), and universal-safe banners (`2560x1440`, `1546x423` center band) locked to `channel.visual_brand`.

## Hard Anti-AI-Slop Rules
- **NEVER draw illustrations, mascots, profiles, banners, or covers using Python PIL/Pillow or raw hand-coded SVG.** LLMs drawing shapes via code produce cheap clipart slop.
- **Always use the 2-stage hybrid pipeline:**
  1. **Base Image (Text-Free):** Generate or fetch a clean, **zero-text** background/subject via `scripts/gen_image.py` (`GEMINI_API_KEY` or `PEXELS_API_KEY`).
  2. **Typography & Safe-Zone Compositor:** Composite sharp headlines, badges, and channel colors via `scripts/render_brand_kit.mjs` (`templates/brand-kit/`).
- **Zero Duplicate Words:** Thumbnail copy (`<= 4` words) must complement, never repeat, the video title (`scripts/yt_title_lint.py --strict`).
- **Clear Duration Corner:** Never place text or focal badges inside the lower-right `220x90` duration keep-out zone (`render_brand_kit.mjs` enforces this mechanically).

## 2-Stage Hybrid Commands

### Stage 1 — Text-Free Base Image (`scripts/gen_image.py`)
```bash
python scripts/gen_image.py --asset thumbnail --subject "marble stoic bust in dramatic shadow" --channel studio/<id>/channel.json --out 03-graphics/bg_thumb.png --json
python scripts/gen_image.py --asset profile --subject "minimalist dark marble emblem" --channel studio/<id>/channel.json --out 03-graphics/bg_profile.png --json
python scripts/gen_image.py --asset banner --subject "wide classical stone colonnade in mist" --channel studio/<id>/channel.json --out 03-graphics/bg_banner.png --json
```

### Stage 2 — Brand Compositor (`scripts/render_brand_kit.mjs`)
```bash
# Thumbnail (1280x720, <2MB)
node scripts/render_brand_kit.mjs --asset thumbnail --channel studio/<id>/channel.json --bg 03-graphics/bg_thumb.png --title "PASS FIRST TRY" --badge "2026 OFFICIAL" --out 07-publish/youtube/thumb.png --json

# Channel Profile (800x800, 560x560 circular safe zone)
node scripts/render_brand_kit.mjs --asset profile --channel studio/<id>/channel.json --bg 03-graphics/bg_profile.png --badge "OFFICIAL" --out 03-graphics/profile_800.png --json

# Channel Banner (2560x1440, 1546x423 universal safe band)
node scripts/render_brand_kit.mjs --asset banner --channel studio/<id>/channel.json --bg 03-graphics/bg_banner.png --subtitle "Weekly Deep Dives & Practice Tests" --badge "NEW EPISODES WEEKLY" --out 03-graphics/banner_2560.png --json
```

## Formula Checklist (Blink Test)
1. **1 Focal Subject + 1 Emotion:** Clean photo/illustration on the right or center; directional dark scrim on the left for text legibility.
2. **2–4 Word Hook:** Bold uppercase display font, high contrast (`--ink` + `--accent`), zero drop-shadow clutter.
3. **Channel Differentiation:** Every channel uses its own `visual_brand` palette, font pair, and `image_style`—never clone the same cover template across different channels.

See [hook-patterns.md](references/hook-patterns.md) for hook copy angles and [yt_title_lint.py](../../scripts/yt_title_lint.py) for title/thumbnail pairing validation.
