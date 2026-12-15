---
name: faceless-and-shorts
description: Faceless slide videos, 9:16 Shorts cut from long videos, captions (SRT + karaoke ASS), platform safe zones, and chapters in CONTENTY. Use when authoring slides for a faceless job, cutting a vertical clip, or generating captions/chapters.
---

# Faceless Video, Shorts & Captions

## 1. Faceless slides (default render path)

Author `03-graphics/slides.json`, one slide per narration segment:

```json
{"slides": [{"headline": "Question 1", "body": "What does a red triangle sign mean?", "alt": "Warning sign question"},
            {"headline": "Answer", "bullets": ["It warns of a hazard ahead"], "callout": "Slow down"}]}
```

Fields: `headline`, `body`, `bullets[]`, `callout`, `alt`. `factory.py run` renders the two longest slides first (`sample_ok`), then all of them, then `assemble.py` builds the video.

Slide rules:
- One focus per slide; if a slide needs two ideas, split the narration segment too.
- Keep text short enough to pass the DOM overflow guard; a failed canary means shorten the copy, not shrink the font.
- Brand colors, fonts and banned visuals come from `channel.visual_brand`. No neon, purple gradients, glassmorphism, or text baked into generated images.
- B-roll and stills need a license row in `06-metadata/sources.json` (`broll.py --query "..." --out 03-graphics/broll --sources 06-metadata/sources.json`).

When slides are not enough (kinetic typography, data stories), build the scene in HyperFrames (`npx hyperframes lint`, `check`, `render`; see `video-motoru` and `gsap-motion`) and use the rendered MP4 as the job's `01-raw/` source in a `recorded` job. Do not mix two renderers inside one job.

## 2. Shorts from a long video

```bash
python scripts/detect_highlights.py studio/jobs/<job>/05-exports/final.mp4 70     # candidate moments (audio energy; confirm against the transcript)
python scripts/factory.py short <job_id> --start 61.2 --end 118.0 [--mode blur_pad] [--ass clip.ass]
```

`short` cuts on word boundaries (`cut_segment.py`), reframes to 1080x1920 (`reframe_vertical.py`), masters loudness and burns captions (`finalize.py`), then runs `qc_gate.py --profile shorts`. Output: `05-exports/short-NN.mp4` + `short-NN-sheet.jpg` (safe-zone contact sheet).

Picking the range: 35–58 s that stand alone — hook, one argument, a closing line. Score candidates with `references/scoring-rubric.md` (threshold 60). Reframe modes: `blur_pad` (screen/faceless), `center_crop`, `letterbox`, `split_dual` (two speakers), `track` (needs `requirements-reframe.txt`).

Channel rule check: some channels are long-only or Shorts-only (`CHANNEL.md`). Do not post both formats to one channel unless its `CHANNEL.md` allows it.

## 3. Captions

```bash
# word-timed transcript of the cut clip
python scripts/transcribe.py studio/jobs/<job>/02-cut/short-01-vert.mp4 short-01 --outdir studio/jobs/<job>/02-cut --words
# 9:16 karaoke ASS (burned in) / 16:9 SRT (uploaded as a separate track)
python scripts/caption_and_chapters.py 02-cut/short-01_timed.json --corrections 06-metadata/caption-corrections.json --ass 02-cut/short-01.ass --karaoke --platform universal
python scripts/caption_and_chapters.py 02-cut/clean_timed.json --srt 05-exports/final.srt
```

- **Long 16:9:** never burn in. Ship `05-exports/*.srt`; `build_publish_pack.py` stages it and `yt_upload.py --captions` uploads it. Max 2 lines x 42 chars, 1–7 s per cue.
- **Vertical 9:16:** burned ASS, 2–3 word blocks, `PlayResX/Y = 1080/1920`. Universal safe box: `MarginL=120`, `MarginR=300`, `MarginV >= 672`. Per-platform numbers: `references/platform-specs.md`. Styles: `references/caption-styles.md`.
- Transcribe the **cut** clip, not the source, so times already match the output.
- Turkish text: use a font with `ç ğ ı İ ö ş ü` (Segoe UI, Inter, Noto Sans) and confirm on the contact sheet.

## 4. Chapters

Write `06-metadata/chapters.txt` (copied into the publish pack) and validate:

```bash
python scripts/caption_and_chapters.py --validate-chapters 06-metadata/chapters.txt --duration <seconds>
```

YouTube requires: first chapter at `00:00`, at least 3 chapters, each at least 10 s, times on the **final** timeline. Chapter titles say what happens at that moment, not "Intro / Body / Outro".
