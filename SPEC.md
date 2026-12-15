# SPEC.md — CONTENTY Contracts

## 1. Job folder

Created by `factory.py new` (via `init_project.py`) under `<studio>/jobs/` (`$STUDIO_JOBS` overrides). `<studio>` is `$CONTENTY_STUDIO` or `<repo>/studio`.

```text
studio/jobs/<job_id>/
├── state.json            job_id, channel_id, channel_lock_sha256, format, topic, current_stage, stages{}
├── receipts/<stage>.json verdict, artifact path + sha256, channel lock sha256, metrics
├── 00-source/            source-brief.md, optional questions.json (enables fact_check)
├── 01-raw/               source footage (recorded flow: exactly one video). Read-only.
├── 02-cut/               clean.mp4 (auto silence cut), optional edit.mp4 (manual cut; takes precedence), *_timed.json transcripts, short-NN intermediates
├── 03-graphics/          slides.json, canary/, frames/, carousels, cards
├── 04-audio/             tts-raw/ (as synthesized), tts/ (mastered + manifest.json), optional music.*
├── 05-exports/           final.mp4, short-NN.mp4, qc_video.json, qc_social.json, data_ok.json, audio_ok.json
├── 06-metadata/          narration.json, chapters.txt, sources.json, voice-dna.md, anti-slop.json, caption-corrections.json
└── 07-publish/           publish-manifest.json, PUBLISH-PLAN.md, youtube/, vertical/, instagram/, x/, companion-site/
```

## 2. Formats and stage flows

| Format | Flow |
| :--- | :--- |
| `faceless` | `strategy_ok → data_ok → audio_ok → sample_ok → rendered → qc_passed → uploaded_private` |
| `recorded` | `strategy_ok → data_ok → rendered → qc_passed → uploaded_private` |

`factory.py run <job>` stops at `qc_passed` unless `--stop-at` names a later stage. `archive` sets `current_stage` to `done`.

## 3. Operator inputs

- `00-source/strategy.json` (both formats). String fields with minimum lengths: `viewer`, `viewer_problem`, `promise`, `why_watch_now`, `hook`, `thumbnail_concept`, `payoff` (15–20 chars), `description_opening` (40). `title_candidates`: at least 3 distinct strings; `title`: exactly one of them; `thumbnail_text`: 1–4 words. Thresholds: title lint score >= 60, hook verdict >= 40; a hook in the scorer's WEAK band passes with `hook_weakest` named in the report (`factory_strategy.py`). On pass the title, thumbnail text and (when the section is empty) the description opening are written to `07-publish/youtube/metadata.md`, and `00-source/outline.md` is seeded if absent.

- `06-metadata/narration.json`: `{"segments": [{"id"?: str, "text": str}]}` or a list of the same.
- `03-graphics/slides.json`: `{"slides": [{"headline", "body", "bullets"[], "callout", "alt"}]}`. Slide N belongs to segment N; counts must match.
- `07-publish/youtube/metadata.md`: `- **Title:** ...` and `- **Thumbnail Text:** ...` lines, then description and chapters. The title must be present before `data_ok`.
- `04-audio/music.<ext>` (optional): looped under the voice.

## 4. Derived contracts

- `04-audio/tts/manifest.json`: per segment `id, file, start, end, duration, text`; durations are measured from the audio. `assemble.py` holds slide N for `duration + gap` (gap default 0.35 s) and refuses a frame/segment count mismatch.
- Loudness target: middle of `channel.audio.lufs_min..lufs_max`; without a channel, `youtube`/`shorts` = -14 LUFS, `podcast` = -16 LUFS; true peak ceiling = limit − 0.5 dB.
- `publish-manifest.json → qc_summary`: `all_gates_passed` is true only when every required QC report in `05-exports/` has `passed: true`; `director_approved` resets to false whenever the pack contents change.
- `publish_adapter.py` refuses to act unless both switches are true and every artifact path stays inside `07-publish/`. `yt_upload.py` always sends `privacyStatus: private`.

## 5. Channel lock

`studio/<id>/channel.json` (required: `schema_version`, `channel_id`, `display_name`, `lang`, `video`, `audio`; a channel without `tts` can only open `recorded` jobs), validated against `templates/factory/channel.schema.json` by convention and by `factory.py new` for the keys below.

| Key | Consumed by |
| :--- | :--- |
| `channel_id`, `lang` | `factory.py`, `audio_verify.py`, `tts_local.py` |
| `video.{fps,width,height,profile}` | `assemble.py`, `qc_gate.py`, slide format choice |
| `audio.{lufs_min,lufs_max,true_peak_max}` | `finalize.py`, `audio_verify.py`, `qc_gate.py` |
| `tts.{backend,voice,speed}` | `tts_local.py`, `doctor.py --channel` |
| `youtube.*` | `yt_upload.py`, `publish_adapter.py` |
| `official_sources` | `fact_check.py` |
| `visual_brand.*` | `gen_image.py`, `render_brand_kit.mjs` |
| `template_path`, `thumbnail_owner`, `vidiq_rules` | read by the agent as guidance (Status: not enforced by code) |

## 6. Exit codes

`0` pass · `1` gate failed / blocked · `2` invalid input or missing tool. `--json` prints one object; failures include `error.code`.

## 7. Status notes

- Speech-recognition check in `audio_ok` runs only when `faster-whisper` is installed (Status: Partial).
- `qc_gate.py` black/freeze scan is skipped for `faceless` jobs because held slides are static by design.
- Carousel, X thread, and companion-site outputs are staged and checked by `build_publish_pack.py` / `social_qc.py` but have no dedicated factory stage (Status: Partial).

## 8. Studio

```text
<studio>/
├── PROFILE.md                 free text, six sections (template: templates/studio/PROFILE.md)
├── <channel_id>/              id: 2-40 chars, lowercase letters, digits, dashes; `jobs` is reserved
│   ├── channel.json           section 5
│   ├── CHANNEL.md, STRATEGY.md
│   └── assets/, scripts/
├── jobs/
└── .secrets/                  client_secret.json, <channel_id>_token.json (relative secret paths resolve here)
```

Studio location, in order: `$CONTENTY_STUDIO`; the engine's parent folder when it contains a `.contenty-studio` marker file (engine embedded in a studio repository); `<repo>/studio`.

A folder is a channel when it contains `channel.json`. `factory.py init` refuses to overwrite an existing `PROFILE.md`; `channel-add` refuses an existing lock. A `faceless` channel needs a `tts` block; a channel without one opens `recorded` jobs only.
