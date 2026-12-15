# ARCHITECTURE.md — CONTENTY

How the factory is put together and why. For task-oriented usage see [`START.md`](./START.md); for exact file formats see [`SPEC.md`](./SPEC.md).

## 1. Design principles

1. **Scripts decide, agents write.** Anything that can be measured or computed is a script with an exit code. Agents and humans supply only what needs judgment: narration, slide text, titles, cut decisions.
2. **Fail closed.** A stage that cannot prove success stops the job. Publishing needs two independent switches: every quality report passed, and a human approved.
3. **Evidence over claims.** Each passed stage leaves a receipt containing the SHA-256 of its output and of the channel lock. A changed file invalidates the receipt.
4. **The studio is data, the engine is shared.** Nothing personal lives in tracked files. `scripts/studio.py` is the only module that knows where the studio is; everything else asks it.
7. **Strategy is a gate, not advice.** A job cannot reach production until its viewer, promise, hook, title and thumbnail idea are written and scored.
5. **Local first.** Python, Node, FFmpeg and a browser are enough. Every network service is optional and off by default.
6. **One home per concern.** Loudness is produced in one script, stage order is defined in one file, and so on (section 5).

## 2. Repository layout

```text
CONTENTY/
├── START.md  CLAUDE.md  ARCHITECTURE.md  SPEC.md  MEMORY.md  PROGRESS.md  README.md
├── AGENT.md  AGENTS.md          pointers to CLAUDE.md for other agent harnesses
├── scripts/                     the engine: deterministic tools (section 4)
├── skills/                      agent guidance, one folder per topic (section 7)
│   └── _library/                third-party skills from skills.sh, reference only (not loaded by default)
├── web/                         Next.js viewer with one job-scoped editorial feedback action (SPEC 10)
├── studio/                      PERSONAL, ignored by Git, relocatable with $CONTENTY_STUDIO
│   ├── PROFILE.md               the creator: background, audience, voice, limits
│   ├── <channel_id>/            one brand per folder
│   │   ├── channel.json         machine lock: voice engine, loudness, resolution, YouTube defaults
│   │   ├── CHANNEL.md           editorial rules: format, tone, limits
│   │   ├── STRATEGY.md          promise, audience, pillars, packaging rules
│   │   └── assets/, scripts/    channel-only material
│   ├── jobs/<job_id>/           one video per folder ($STUDIO_JOBS overrides the location)
│   └── .secrets/                OAuth client secret and per-channel tokens
├── templates/
│   ├── carousel/                slide, card and thumbnail HTML + base.css (rendered by render_carousel.mjs)
│   ├── brand-kit/               thumbnail, banner, profile HTML (rendered by render_brand_kit.mjs)
│   ├── studio/                  PROFILE.md and channel skeleton copied by `factory.py init` / `channel-add`
│   ├── factory/                 channel.schema.json
│   └── kurgu-atolyesi/, video-motoru/   working notes used by the two HyperFrames skills
├── brand/                       cross-channel defaults: ANTI-SLOP list, voice-DNA template, format presets
├── docs/                        OAuth setup, publishing adapters, playbooks/
├── plugins/
│   ├── contenty-studio/         harness packaging: plugin manifest, optional MCP profiles
│   └── contenty-cloud-gen/      opt-in paid cloud generation skills and their notes
├── references/                  catalogs of external tools and candidates not adopted
├── tests/smoke.py               engine smoke test
├── tests/review.mjs             isolated browser and restart test for editorial feedback
└── .claude/settings.json        hook that protects channel locks
```

## 3. Job lifecycle

```mermaid
flowchart LR
    ST["strategy.json<br/>viewer · promise · hook · titles · thumbnail"] --> SO[strategy_ok]
    SO --> IN["Content written by operator<br/>narration.json · slides.json<br/>or one video in 01-raw/"]
    IN --> D[data_ok]
    D --> A[audio_ok]
    A --> S[sample_ok]
    S --> R[rendered]
    D -. recorded flow .-> R
    R --> Q[qc_passed]
    Q --> T["targets_ok<br/>clips.json → platform outputs → artifacts.json"]
    T --> AP{{"approve — human"}}
    AP --> U[uploaded_private]
    U --> AR["archive — human"]
```

| Stage | Flow | Work performed | Receipt artifact |
| :--- | :--- | :--- | :--- |
| `strategy_ok` | all | `00-source/strategy.json` complete; at least three title candidates and one chosen; `yt_title_lint.py` and `yt_hookscore.py` above threshold; title and thumbnail text written into `metadata.md` | `05-exports/strategy_ok.json` |
| `live_ready` | live | Writes `07-publish/youtube/live-pack.md` (title, description opening, thumbnail text from `strategy.json`) and renders `thumbnail.png` on a plain background unless one exists | `07-publish/youtube/live-pack.md` |
| `data_ok` | all | Inputs exist and are well-formed; title present; slides and segments match 1:1; `fact_check.py` when `00-source/questions.json` exists | `05-exports/data_ok.json` |
| `audio_ok` | faceless | `tts_local.py` synthesizes each segment → `finalize.normalize` masters each one → `audio_verify.py` measures loudness (and word error rate when `faster-whisper` is installed) | `05-exports/audio_ok.json` |
| `sample_ok` | faceless | `render_carousel.mjs --canary 2` renders two sample slides and fails on text overflow | `03-graphics/canary/render_report.json` |
| `rendered` | all | faceless: full slide render + `assemble.py`. recorded and live: `remove-silence.py` (or the manual `02-cut/edit.mp4`) + `finalize.py` | `05-exports/final.mp4` |
| `qc_passed` | all | `qc_gate.py` (format, loudness, true peak, dropouts) → thumbnail (`render_brand_kit.mjs`: approved thumbnail text over `03-graphics/thumbnail-bg.*` or a frame of the video; an existing `thumbnail.png` is kept) → `build_publish_pack.py` → `social_qc.py` → `build_publish_pack.py`; requires `all_gates_passed` | `05-exports/qc_video.json` |
| `targets_ok` | all | Each clip in `00-source/clips.json` is cut (`cut_segment.py`), reframed when a `9:16` target needs it (`reframe_vertical.py --mode blur_pad`), mastered (`finalize.py`), checked (`qc_gate.py`, duration and frame size) into `07-publish/<platform>/<clip_id>-<format>.mp4`; `07-publish/artifacts.json` lists master and clips (SPEC 9) | `07-publish/artifacts.json` |
| `uploaded_private` | faceless, recorded | `stage_gate.py verify qc_passed`, requires `director_approved` and an unchanged `artifacts.json` (`APPROVAL_STALE`), refuses after an unconfirmed attempt (`UPLOAD_OUTCOME_UNKNOWN`), then `publish_adapter.py --adapter youtube --execute` | `05-exports/upload.json` |

`factory.py run` walks the list for the job's format, calls the runner, and on success calls `stage_gate.py record`, which writes `receipts/<stage>.json` and updates `state.json`. `factory.py check` recomputes every hash. Each job carries its own `flow` and `targets` in `state.json` (older jobs fall back to the defaults). Default stop is `targets_ok`; `uploaded_private` needs `--stop-at`.

### State lives in three files

| File | Owner | Answers |
| :--- | :--- | :--- |
| `state.json` | `init_project.py`, `stage_gate.py` | Which channel, which format, which stage is current |
| `receipts/<stage>.json` | `stage_gate.py` | What exactly passed, with hashes |
| `07-publish/publish-manifest.json` | `build_publish_pack.py`, `factory.py approve` | What will be published, whether QC passed, whether a human approved |

There is no queue file. `factory.py status` scans `studio/jobs/*/state.json`.

## 4. Script catalog

All Python scripts accept `--help`. Most accept `--json`. Exit codes: `0` pass, `1` gate failed or blocked, `2` invalid input or missing tool.

### Orchestration

| Script | Role |
| :--- | :--- |
| `factory.py` | Operator CLI: `init`, `channel-add`, `new`, `status`, `run`, `check`, `approve`, `short`, `archive` |
| `studio.py` | Single owner of studio paths; creates the studio and channels from `templates/studio/` |
| `factory_strategy.py` | The `strategy_ok` gate: field checks, title and hook scoring, packaging hand-off |
| `factory_flow.py` | Stage order per format (loaded from `templates/factory/flows.json`) and the runner for each stage up to `qc_passed`, plus `uploaded_private` |
| `factory_targets.py` | Targets (`platforms.json`), `clips.json` parsing, and the `targets_ok` and `live_ready` runners |
| `stage_gate.py` | Writes and verifies receipts; `hook-check` guards channel locks |
| `init_project.py` | Creates the job folder skeleton and `state.json` |

### Voice and audio

| Script | Role |
| :--- | :--- |
| `tts_local.py` | Narration JSON → per-segment WAV + manifest. Backends: `kokoro`, `piper`, `chatterbox`, `edge` |
| `finalize.py` | Two-pass EBU R128 loudness master; optional caption burn-in. The only place loudness is set |
| `audio_verify.py` | Per-segment loudness, true peak and optional speech-recognition check |
| `remove-silence.py` | Cuts silent ranges from a recording in one re-encode with short fades |
| `transcribe.py` | `faster-whisper` transcript with word timings |
| `meditation_loop.py` | Hours-long seamless audio/visual loop at low frame rate |

### Picture

| Script | Role |
| :--- | :--- |
| `render_carousel.mjs` | JSON spec → PNG slides, carousels, X cards; overflow guard; canary mode |
| `assemble.py` | Slide frames + voice manifest (+ music) → mastered MP4; slide N held for segment N's measured duration |
| `cut_segment.py` | Extracts a time range, snapped to word boundaries, with audio fades |
| `reframe_vertical.py` | 16:9 → 9:16 / 4:5 / 1:1 (`blur_pad`, `center_crop`, `letterbox`, `split_dual`, `track`) |
| `caption_and_chapters.py` | Word-timed transcript → SRT or karaoke ASS; chapter list validation |
| `detect_highlights.py` | Candidate moments from audio energy and scene changes |
| `broll.py` | Pexels/Pixabay stock footage with cache and license log |
| `extract_reference.py` | Breaks a reference video into keyframes and cut cadence notes |
| `slides2png.py`, `grabshot.py` | reveal.js deck → PNGs; clipboard image → PNG |

### Packaging and growth

| Script | Role |
| :--- | :--- |
| `gen_image.py` | Base image for thumbnail, banner or profile (Gemini or Pexels) |
| `render_brand_kit.mjs` | Composes thumbnail, banner, profile from templates and channel brand tokens |
| `browser_path.mjs` | The one browser lookup both renderers import (Playwright, Chrome, Edge, Brave) |
| `build_publish_pack.py` | Stages publishable files under `07-publish/` and derives the manifest from QC reports |
| `yt_title_lint.py`, `yt_hookscore.py` | Lint a title/thumbnail pair; score a hook before recording |
| `yt_deadair.py`, `yt_retention.py` | Dead-air cut list from a transcript; retention leaks from a Studio export |
| `fact_check.py` | Multi-provider fact check against the channel's official sources |

### Gates and publishing

| Script | Role |
| :--- | :--- |
| `qc_gate.py`, `qc_checks.py` | Audio/video gate: resolution, frame rate, loudness, true peak, dropouts, black/frozen frames, safe-zone contact sheet |
| `social_qc.py` | Copy and card gate: empty pack, missing title, platform limits, banned phrases |
| `publish_adapter.py` | Fail-closed publisher; dry run unless `--execute`; refuses without both manifest switches |
| `yt_upload.py` | YouTube Data API upload, always `private` |

### Live and hygiene

| Script | Role |
| :--- | :--- |
| `obs_ws.py`, `obs_events.py`, `obs_health.py`, `obs_hotkeys.py` | OBS WebSocket client, marker recorder, machine health check, hotkey setup |
| `doctor.py` | Environment report; with `--channel`, fails when that channel cannot run here |
| `check_repo.py` | Syntax of every script, JSON validity, no personal paths, no wikilinks |
| `install_plugin.py`, `bootstrap.ps1` | Link skills into an agent harness; Windows one-shot install |

## 5. Single owners

| Concern | Owner |
| :--- | :--- |
| Where personal data lives | `studio.py` |
| Strategy thresholds | `factory_strategy.py` |
| Stage order | `templates/factory/flows.json` (loaded by `factory_flow.py`) |
| What each stage runs | `factory_flow.py`, `factory_targets.py` |
| Receipts, hash verification, lock guard | `stage_gate.py` |
| Loudness target and mastering, caption burn-in | `finalize.py` |
| QC thresholds and profiles | `qc_checks.py` |
| Editorial feedback | `web/lib/review.ts` parses submissions, `web/lib/review-store.ts` resolves revisions and owns local persistence. The job page binds the server action to its job. |
| Publish manifest and its two switches | `build_publish_pack.py` (+ `factory.py approve`) |
| Voice backend selection | `tts_local.py`, driven by `channel.tts` |
| Slide geometry and overflow rules | `render_carousel.mjs` + `templates/carousel/` |

## 6. Render paths

| Path | Use for | Tools |
| :--- | :--- | :--- |
| Slide assembly (default) | Explainers, quizzes, essays | `render_carousel.mjs` → `assemble.py` |
| Recorded | Your footage, or any clip rendered elsewhere | `remove-silence.py` → `finalize.py` |
| Ambient loop | Sleep, meditation, long background videos | `meditation_loop.py` |
| Motion scene | Kinetic typography, data stories | HyperFrames CLI → clip → recorded path |

A job uses exactly one path. Mixed needs are solved by rendering a clip first and feeding it to a `recorded` job.

## 7. Agent layer

| Skill | Load when |
| :--- | :--- |
| `onboarding` | No studio yet, missing profile, or a new channel: the ten-minute interview |
| `studio-router` | Always first in production: maps the request to a command and one other skill |
| `youtube-growth` | Writing hooks, titles, retention structure |
| `audio-and-roughcut` | Writing narration, fixing audio gates, cleaning a voice track |
| `faceless-and-shorts` | Writing slides, cutting Shorts, captions, chapters |
| `video-edit-core` | Cutting recorded footage by hand |
| `thumbnail-factory` | Thumbnail, banner, profile image |
| `content-repurpose`, `carousel-and-cards` | Turning one source into carousel, cards, thread |
| `channel-ops-and-obs` | Recording or streaming with OBS |
| `video-motoru`, `gsap-motion`, `diagram-svg` | HyperFrames motion scenes, animation rules, SVG diagrams |
| `ajanla-video-kurgu`, `sunum-sitesi` | Agent-driven edit workflow notes; companion presentation site |

`scripts/install_plugin.py claude|antigravity` links `skills/` into the harness. `.claude/settings.json` runs `stage_gate.py hook-check` before every write and shell command and blocks changes to any `channel.json` unless `CONTENTY_ALLOW_CHANNEL_LOCK_EDIT=1`. MCP servers are optional; profiles are in `plugins/contenty-studio/profiles/`.

## 8. External services

| Service | Used by | Needed for |
| :--- | :--- | :--- |
| YouTube Data API v3 (OAuth) | `yt_upload.py` | Private upload |
| Pexels, Pixabay | `broll.py`, `gen_image.py` | Stock footage, base images |
| Gemini | `gen_image.py`, `fact_check.py` | Base images, fact check |
| Perplexity, OpenRouter | `fact_check.py` | Fact check |
| Postiz CLI | `publish_adapter.py` | Draft social posts |

None is required to produce and quality-check a video.

## 9. Extending

| To add | Do |
| :--- | :--- |
| A channel | `factory.py channel-add` (or the onboarding skill); never by copying files into tracked folders |
| A stage | Add a runner in `factory_flow.py` or `factory_targets.py`, add its name to `stage_gate.STAGES` and to `flows.json`, extend `tests/smoke.py` |
| A tool | New script in `scripts/` with `--help`, `--json`, coded errors, `allow_abbrev=False`; list it in section 4 |
| A slide format | New HTML in `templates/carousel/` and an entry in the format table of `render_carousel.mjs` |
| A skill | New `skills/<name>/SKILL.md` that names only commands existing in this repo; add a row in section 7 and in `studio-router` |

Every source file stays under 400 lines; split a module before it reaches the limit.
