---
name: youtube-growth
description: Data-driven YouTube script hooks, title+thumbnail pairing lint, audience retention leak analysis, dead-air EDL detection, and SEO/CTR playbooks. Uses local zero-dependency Python tools.
license: MIT
---

# YouTube Growth, Hook & Packaging (`youtube-growth`)

Adapted from `Jakeschincariol/youtube-agent-skill` (MIT) and `AgriciDaniel/claude-youtube` (MIT).

## 1. Local Analysis Tools (`scripts/`, EN & TR)
- **Hook Scoring (21 formulas, weakest-link weighting, EN & TR):**
  ```bash
  python scripts/yt_hookscore.py --lang tr --hook "Açılış cümlen buraya" --json
  python scripts/yt_hookscore.py --lang auto hooks.txt
  ```
  Reference formulas live in `scripts/hooks.json`.
- **Title + Thumbnail Pairing Lint (40/60/100 char limits + duplicate word check):**
  ```bash
  python scripts/yt_title_lint.py --lang tr --title "Video Başlığı" --thumb "KAPAK METNİ" --json
  ```
  Rule: Never repeat thumbnail words in the title — title and thumbnail are one click unit.
- **Audience Retention Leak Analyzer (YouTube Studio CSV):**
  ```bash
  python scripts/yt_retention.py retention.csv --transcript captions.srt --json
  ```
  Reports `HOOK LEAK` (first 30s), `CLIFFS` (steepest drops with spoken context), and `SLIDE` (mid-video bleed).
- **Dead-Air / Transcript EDL (EN & TR):**
  ```bash
  python scripts/yt_deadair.py transcript.srt --lang tr --floor 0.35 --json
  ```

## 2. Kallaway 3-Hook Alignment & Multi-Variant Hook Matrix (`H1/H2/H3`)
Before recording a long video or cutting vertical clips, score 3 candidate hook angles (`H1`, `H2`, `H3`) and align all 3 channels of the opening:
1. **Visual Hook (0–3s):** Concrete screen state, diagram contrast, or physical motion matching the spoken claim.
2. **Spoken Hook (0–15s):** Must pass `yt_hookscore.py` (`verdict >= 60`, 9–24 words, concrete number/name + clear stake + open curiosity gap).
3. **Text Overlay / Thumbnail:** Complements (never duplicates) the spoken line and title.

## 3. Playbook References (`references/`)
Read the targeted reference before drafting scripts, thumbnails, or metadata:
- `references/retention-scripting-guide.md` — Cold opens, open loops, pattern interrupts, pacing beats.
- `references/thumbnail-ctr-guide.md` — 3-element rule, focal hierarchy, mobile contrast, curiosity gap.
- `references/seo-playbook.md` — Search intent, keyword placement, chapter & description structure.
