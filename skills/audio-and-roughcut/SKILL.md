---
name: audio-and-roughcut
description: Voice, loudness, silence removal, transcription, and local TTS for CONTENTY jobs. Use when preparing narration for a faceless video, cleaning a recorded voice track, or debugging a failed `audio_ok` / loudness gate.
---

# Audio & Rough Cut

## 1. Loudness is produced in one place

`scripts/finalize.py` is the only tool that masters loudness (two-pass EBU R128 `loudnorm`, linear mode). Never hand-roll a single-pass `loudnorm`; it misses the target on short clips.

```bash
python scripts/finalize.py in.mp4 out.mp4 --channel studio/<id>/channel.json   # target = middle of the channel LUFS range
python scripts/finalize.py in.wav out.wav --profile podcast                      # -16 LUFS; youtube/shorts = -14
```

| Target | LUFS | True peak |
| :--- | :--- | :--- |
| YouTube / Shorts | -14 | <= -1.0 dBTP |
| Podcast | -16 | <= -1.0 dBTP |
| Channel lock | `audio.lufs_min..lufs_max` in `channel.json` | `audio.true_peak_max` |

## 2. Narration for a faceless job

Write `06-metadata/narration.json`; one segment per slide, same order as `03-graphics/slides.json`:

```json
{"segments": [{"id": "01-hook", "text": "First sentence the viewer hears."}, {"id": "02-setup", "text": "..."}]}
```

`factory.py run <job>` then synthesizes (`tts_local.py`, backend from `channel.tts`), masters every segment, and verifies it (`audio_verify.py`). The manifest at `04-audio/tts/manifest.json` carries the **measured** duration of each segment; `assemble.py` holds each slide for exactly that long, so voice and picture cannot drift.

Writing rules that survive TTS:
- One idea per segment, 1–3 sentences. Long segments make long frozen slides.
- Spell numbers, units and abbreviations the way they should be spoken.
- If `faster-whisper` is installed, `audio_verify.py` transcribes the result and fails above 8% word error; fix the spelling of the words it lists, do not raise the threshold.

Backends (`python scripts/tts_local.py --help`): `kokoro` (English; package or `KOKORO_URL` server), `piper` (external CLI; check the voice license), `chatterbox` (existing local server only; upstream retired it), `edge` (online draft, needs `--allow-unofficial-online`). `auto` fails loudly when none is available. No paid voice or music SaaS (ElevenLabs, Suno, Udio).

## 3. Recorded voice

```bash
python scripts/remove-silence.py 01-raw/take.mp4 02-cut/clean.mp4 [--db -30 --min 0.6 --pad 0.12]
```

- Cut retakes first (raw timecodes), silence second.
- Podcast pacing: raise `--min` to `0.8` and `--pad` to `0.25` so breaths survive.
- A noisy room is fixed at the source (OBS Noise Gate → RNNoise → Compressor, see `channel-ops-and-obs`), not by boosting afterwards.

## 4. Transcription

```bash
python scripts/transcribe.py 02-cut/clean.mp4 clean --outdir 02-cut --words --lang en --glossary 06-metadata/caption-corrections.json
```

Outputs `02-cut/clean_timed.json` (segments + words) and `clean_narration.txt`. Never use an `.en` model for Turkish. Feed proper nouns through `--glossary` so they are spelled right at the source.

## 5. Music bed

Drop a CC0 / YouTube Audio Library track at `04-audio/music.mp3`; `assemble.py` loops it under the voice at gain `0.12`. Log its license in `06-metadata/sources.json`. For hours-long ambient videos use `scripts/meditation_loop.py` (seamless crossfaded loop, low fps) instead of the slide pipeline.
