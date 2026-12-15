---
name: video-edit-core
description: Correctness rules and FFmpeg recipes for cutting recorded footage (talking head, screen, stream, podcast) in CONTENTY. Use when a job needs manual cuts, retake removal, or overlays beyond what `factory.py run` does on its own.
---

# Video Edit Core

`factory.py run` already handles the default recorded flow (`remove-silence.py` → `finalize.py` → `qc_gate.py`). Load this skill only when you must intervene by hand. Rules here are adapted from [browser-use/video-use](https://github.com/browser-use/video-use) (MIT).

## 1. Order of operations (do not reorder)

1. **Inspect:** `ffprobe` the source. If it is VFR (OBS, phone, screen capture), convert to CFR before any cut: `ffmpeg -i in.mp4 -vf fps=30 -c:a copy cfr.mp4`.
2. **Transcribe with word timings:** `python scripts/transcribe.py 01-raw/src.mp4 src --outdir 02-cut --words` → `02-cut/src_timed.json`.
3. **Cut retakes/flubs first**, using timecodes of the raw file (`cut_segment.py` per kept range, or one `ffmpeg` `select`/`aselect` pass).
4. **Then remove silence:** `python scripts/remove-silence.py in.mp4 02-cut/clean.mp4` (FFmpeg `silencedetect`, single re-encode, 15 ms fades).
5. **Overlays and reframing** (`reframe_vertical.py`).
6. **Captions last, loudness last:** `python scripts/finalize.py in.mp4 05-exports/final.mp4 --channel studio/<id>/channel.json [--ass subs.ass]`.
7. **Measure, never eyeball:** `python scripts/qc_gate.py 05-exports/final.mp4 --channel ... --out-report 05-exports/qc_video.json`.

After a manual edit, save the result as `02-cut/edit.mp4` and run `factory.py run <job> --from rendered`. The stage then skips automatic silence removal, masters `edit.mp4` into `05-exports/final.mp4`, and records a fresh receipt. Never overwrite `05-exports/final.mp4` by hand: `factory.py check` will fail on the stale receipt hash.

## 2. Hard rules (each one prevents a silently broken output)

1. Captions are burned **after** every crop and overlay, never before a 9:16 reframe.
2. Never cut inside a word: snap to word boundaries with a 30–200 ms margin (`cut_segment.py --words` does this).
3. Every cut boundary gets a 4–30 ms audio fade, or it pops.
4. Never collapse pauses to digital zero; keep room tone.
5. Overlay clips need `setpts=PTS-STARTPTS+T/TB`, or the animation starts mid-way.
6. Remap subtitle times after cutting: `output_time = word.start - seg_start + seg_offset`. Simpler: re-transcribe the cut file.
7. `01-raw/` is read-only. `finalize.py` refuses in-place output.
8. `-14 LUFS` alone does not prevent clipping; true peak must be `<= -1.0 dBTP` (`finalize.py` targets 0.5 dB below the limit).
9. Do not lift room noise below about `-40 LUFS` up to speech level; it only amplifies the floor.
10. HDR/BT.2020 sources must be tone-mapped before SDR encoding or colors wash out.

## 3. Cutting one range

```bash
python scripts/cut_segment.py 02-cut/clean.mp4 02-cut/part-01.mp4 --start 61.2 --end 118.0 --words 02-cut/src_timed.json
```

## 4. Self-check after any manual cut

Extract a frame and 2 s of audio around each cut boundary and inspect them before reporting success. At most three fix-and-rerender rounds; then stop and report what still fails.

```bash
ffmpeg -ss <cut_time - 1> -t 2 -i out.mp4 -vf fps=5,tile=10x1 -frames:v 1 boundary.png
```

## 5. Windows notes

- Subtitle filters break on drive-letter colons; `finalize.py` runs FFmpeg from the subtitle's folder for this reason. Do the same in hand-written commands.
- `drawtext` needs an explicit font file (`C:/Windows/Fonts/segoeui.ttf`), not a family name.
