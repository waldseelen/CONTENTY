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

Stage order per format (`faceless`, `recorded`, `live`) is owned by `templates/factory/flows.json` (section 9).

`factory.py run <job>` stops at `targets_ok` unless `--stop-at` names another stage of the job's flow. `archive` sets `current_stage` to `done`.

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

## 9. Sources, targets and flows

A job is one **source** and one or more **targets**.

- **Source** is `state.json` `format`: `faceless`, `recorded` or `live`. Stage order per source lives in `templates/factory/flows.json` (the single owner; `factory_flow.py` loads it, the viewer labels stages from it).
- **Target** is `<platform>:<format>`, a key of `templates/factory/platforms.json` (aspect, size, `max_seconds`, `title_max`, `caption_max`, `safe_zone`, `upload`). Formats: `long`, `short`, `clip` (keeps the source shape), `live`.

`state.json` carries two more fields, written by `factory.py new`:

| Field | Meaning | When absent (jobs opened before this contract) |
| :--- | :--- | :--- |
| `targets` | Ordered list of target ids. The first is the **master**: the video the main flow renders. | `["youtube:long"]` |
| `flow` | Ordered stage names for this job, copied from `flows.json` at creation. | `flows.json` `sources[format].stages` |

Rules:

- `factory.py new --target <id>` is repeatable; the default is `youtube:long`. An unknown id fails with `TARGET_UNKNOWN`.
- The master target's orientation must match the channel lock's `video` size, else `TARGET_ASPECT_MISMATCH`. A master of format `clip` is refused.
- A `live` source requires the master `youtube:live`, and `youtube:live` is valid only for a `live` source.
- Extra targets (every target after the first) must have format `short` or `clip`. They are produced from clips.

### 9.1 Clips: `00-source/clips.json`

Required as soon as a job has an extra target. Written by the operator or agent after the master is rendered.

```json
{ "clips": [ { "id": "c1", "start": 61.2, "end": 118.0, "targets": ["youtube:short", "x:clip"],
               "title": "...", "caption": "...", "why": "one sentence: why this moment stands alone" } ] }
```

- `id`: `^[a-z0-9][a-z0-9-]{0,23}$`, unique. `start` < `end`, seconds in the master video.
- `targets`: subset of the job's extra targets. Every extra target needs at least one clip (`CLIPS_MISSING`).
- `end - start` must not exceed the target's `max_seconds` (`CLIP_TOO_LONG`). `title` and `caption` must fit `title_max` / `caption_max` when those are set (`CLIP_TEXT_TOO_LONG`). `caption` and `why` are required, `title` only when the target has a `title_max`.
- A clip is cut once per target. A target with `aspect: source` keeps the master's shape; a `9:16` target is reframed. Cutting and reframing are separate steps.

### 9.2 Stage `targets_ok` and `07-publish/artifacts.json`

`targets_ok` follows `qc_passed` in every flow. It renders each clip for each of its targets into `07-publish/<platform>/<clip_id>-<format>.mp4`, checks duration and frame size against the target, and writes the artifact list. The list is the stage's hashed artifact and the only file a viewer needs to find every deliverable.

```json
{ "schema_version": "1.0.0", "job_id": "...", "generated_at": "ISO-8601",
  "artifacts": [
    { "id": "master-video", "role": "master", "target": "youtube:long", "kind": "video",
      "path": "07-publish/youtube/<file>.mp4", "sha256": "...", "bytes": 0,
      "width": 1920, "height": 1080, "duration_s": 0.0 },
    { "id": "master-thumbnail", "role": "master", "target": "youtube:long", "kind": "image",
      "path": "07-publish/youtube/thumbnail.png", "sha256": "...", "bytes": 0, "width": 1280, "height": 720 },
    { "id": "master-metadata", "role": "master", "target": "youtube:long", "kind": "text",
      "path": "07-publish/youtube/metadata.md", "sha256": "...", "bytes": 0 },
    { "id": "c1-youtube-short", "role": "clip", "target": "youtube:short", "kind": "video",
      "path": "07-publish/youtube/c1-short.mp4", "sha256": "...", "bytes": 0,
      "width": 1080, "height": 1920, "duration_s": 0.0,
      "clip_id": "c1", "start": 61.2, "end": 118.0, "title": "...", "caption": "...", "why": "..." } ] }
```

`path` is relative to the job folder with forward slashes. `kind` is `video`, `image` or `text`. A job with only a master target still gets the list (master entries only).

### 9.3 Approval and upload safety

- `factory.py approve` requires `current_stage` `targets_ok` and stores the SHA-256 of `artifacts.json` in `publish-manifest.json` as `qc_summary.approved_artifacts_sha256`.
- `uploaded_private` refuses with `APPROVAL_STALE` when the current `artifacts.json` hash differs from the approved one: any change after approval needs a new approval.
- When the Google API packages or the OAuth files are missing the stage refuses with `UPLOAD_NOT_CONFIGURED` before anything is written or sent.
- Before calling the uploader the stage writes `05-exports/upload_attempt.json`. If that file exists and `05-exports/upload.json` does not, the stage refuses with `UPLOAD_OUTCOME_UNKNOWN`: a previous attempt may have reached YouTube. The human checks YouTube Studio and deletes the attempt file to retry. The engine never retries on its own.
- Only the master of a `faceless` or `recorded` job is uploaded, always private. Every other target is a pack for manual upload.

Error codes of this section: `TARGET_UNKNOWN`, `TARGET_ASPECT_MISMATCH`, `TARGET_MASTER_INVALID` (a clip or a live mismatch as master), `TARGET_EXTRA_INVALID`, `CLIPS_MISSING`, `CLIPS_INVALID`, `CLIP_ID_INVALID`, `CLIP_RANGE_INVALID`, `CLIP_TARGET_INVALID`, `CLIP_TOO_LONG`, `CLIP_TEXT_TOO_LONG`, `CLIP_OUT_OF_RANGE` (ends after the master), `TARGET_SIZE_MISMATCH` (rendered frame differs from the target), `MASTER_MISSING`, `MASTER_ARTIFACT_MISSING`, `NOT_READY_FOR_APPROVAL`, `APPROVAL_STALE`, `UPLOAD_NOT_CONFIGURED`, `UPLOAD_OUTCOME_UNKNOWN`.

### 9.4 Live source

Flow: `strategy_ok → live_ready → data_ok → rendered → qc_passed → targets_ok`. `live_ready` writes `07-publish/youtube/live-pack.md` (title, description opening, thumbnail text from `strategy.json`) and renders `07-publish/youtube/thumbnail.png` on a plain background unless one exists; the pack file is its artifact. The creator then streams. The recording goes into `01-raw/` and the rest runs like a `recorded` job. There is no upload stage: the stream is already on the platform.

## 10. Viewer (`web/`)

The Next.js app binds to `127.0.0.1`. It reads studio files per §8, with jobs under the studio's `jobs/` folder. It does not use the engine-only `STUDIO_JOBS` override. The Files tab previews text and subtitles up to 512 KiB per file. The media route serves studio-relative paths with byte ranges, excluding traversal, absolute paths, NUL and secrets. The app has no database, command runner, release approval or uploader.

### 10.1 Editorial feedback

The sole mutation is the job page's local server action for `?tab=review`. It binds the job ID on the server, checks the loopback host and matching origin, validates the state and rejects redirected directories. A missing feedback folder is normal. Create it on the first valid write. Block inaccessible or unsafe storage.

One immutable UTF-8 JSON file per submission lives at `06-metadata/review/<id>.json`. Publishing the completed temporary file uses an exclusive hard link on the same local filesystem. The storage volume must support hard links. A retry of an existing ID with the same normalized payload returns the saved record, even after a new render. A different payload conflicts. New submissions check the current inventory and revision.

| Field | Contract |
| --- | --- |
| `id`, `jobId`, `createdAt` | Lowercase UUID matching the filename, server-bound job, UTC ISO timestamp |
| `target`, `revision` | Job-relative path with forward slashes and a preview fingerprint, or empty target and `job` for general comments |
| `decision` | `comment`, `accept`, `reject`, `favorite` or image-only `thumbnail`. Whole job permits only `comment`. |
| `note` | Trimmed text, up to 2,000 UTF-16 code units. Required for comments. |
| `atMs`, `paragraph` | Nullable mutually exclusive anchors. Nonnegative integer media milliseconds or a one-based paragraph index. Two nulls address the whole file or job. |

For media and text, the preview fingerprint is SHA-256 of the UTF-8 pipe-joined job-relative path and Node bigint lstat values `ino`, `size`, `mtimeNs`, `ctimeNs`, in order. A new fingerprint requires a new review. Publication integrity uses separate content hashes. The inventory scans up to 800 entries across job folders, descends two levels inside each and limits combined text previews to 512 KiB. A missing item is never assumed to match an earlier version.

Sort by `createdAt` then ID descending. For the same target, revision and anchor, the first acceptance or rejection supersedes earlier verdicts. The first thumbnail decision is the job-wide selection, even beyond the first 100 visible entries. A replaced cover stays marked as historical. Never automatically substitute another file. The viewer expands in 100-entry increments. The single-job scan is capped at 4,096 JSON files, with writes blocked at capacity. Invalid records produce a warning. Originals, locks, stage receipts and publishing approval are outside this mutation.

