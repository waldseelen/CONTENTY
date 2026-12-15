# START.md — Orientation

Read this first if you are new here, human or agent. It answers three questions: what this repository can do, where everything is, and which command to run for the thing you want.

- Rules that bind every change: [`CLAUDE.md`](./CLAUDE.md)
- How the system is built: [`ARCHITECTURE.md`](./ARCHITECTURE.md)
- Exact file and stage contracts: [`SPEC.md`](./SPEC.md)
- Known traps: [`MEMORY.md`](./MEMORY.md)
- What was last verified, and what was not: [`PROGRESS.md`](./PROGRESS.md)

---

## 1. What CONTENTY is

A video factory that runs on your own machine. You bring an idea or a raw recording; it takes you through strategy, script, voice, edit, captions, packaging and quality checks, and after your approval uploads a **private** draft to YouTube. It is built so that someone who has never edited a video can finish one properly.

Two things are kept apart on purpose:

| | The engine (this repository) | Your studio (`studio/`) |
| :--- | :--- | :--- |
| Holds | scripts, skills, templates, documents | your profile, your channels, your assets, your videos |
| Belongs to | everyone; open source | only you |
| Git | tracked and shared | ignored; never leaves your machine unless you decide so |

```text
studio/
├── PROFILE.md            who you are, who you talk to, how you sound
├── <channel-1>/          channel.json (locked settings), CHANNEL.md, STRATEGY.md, assets/, scripts/
├── <channel-2>/
├── jobs/<job_id>/        one folder per video
└── .secrets/             YouTube client secret and tokens
```

Three words explain the rest:

| Word | Meaning |
| :--- | :--- |
| **Channel** | A brand: its voice, loudness, resolution, look, editorial rules. Locked so every video is consistent. |
| **Job** | One video: its inputs, intermediates, outputs, and proof of each passed check. |
| **Stage** | One checked step of a job. It passes only when its script succeeds, and the result is recorded with a file hash (a *receipt*). |

The factory writes no creative content by itself. You or your agent write the strategy, the script, the slide text; the factory does everything mechanical and refuses to continue when a check fails.

## 2. What you can make

| Output | How | Status |
| :--- | :--- | :--- |
| Faceless video (slides + synthetic voice + optional music) | `faceless` job | Working end to end |
| Video from your own recording (talking head, screen, stream, podcast) | `recorded` job | Working end to end |
| Vertical 9:16 Short cut from a finished job | `factory.py short` | Working |
| Platform outputs (Shorts, X clips, ...) from clips you pick | `factory.py new --target ...` + `00-source/clips.json`, stage `targets_ok` | Working; `reframe_vertical.py --mode blur_pad` needs only FFmpeg |
| Livestream pack (title, description, thumbnail) | `factory.py new --format live --target youtube:live`, stage `live_ready` | Working |
| Title, thumbnail text and concept, description opening | `strategy_ok` stage | Working; checked by local linters |
| Captions, chapter validation | `finalize.py --ass`, `caption_and_chapters.py` | Working; transcription needs `faster-whisper` |
| Thumbnail | `render_brand_kit.mjs` | Made at `qc_passed` from the approved thumbnail text over a frame of the video; `03-graphics/thumbnail-bg.*` replaces the frame, an existing `thumbnail.png` is kept |
| Channel banner, profile image | `gen_image.py` + `render_brand_kit.mjs` | Standalone tools |
| Instagram carousel, X cards, thread | `render_carousel.mjs` + `social_qc.py` | Standalone tools |
| Hours-long ambient video | `meditation_loop.py` | Not re-verified |
| Private YouTube upload | `factory.py run <job> --stop-at uploaded_private` | Needs OAuth setup |

Current verification results are in [`PROGRESS.md`](./PROGRESS.md).

## 3. First-time setup

```bash
npm install                                   # slide renderer, HyperFrames
python -m pip install -r requirements.txt     # core Python tools
python -m pip install -r requirements-tts.txt # a voice engine, only for faceless videos
npm run check                                 # repository is consistent
npm run smoke                                 # the whole pipeline works on this machine
```

You also need FFmpeg and FFprobe on `PATH` and one Chromium-family browser (Chrome, Edge or Brave). Per-OS notes: [`installs.md`](./installs.md).

### Create your studio

**With an agent (recommended):** open this folder in Claude Code and say "set me up". The agent runs the [`onboarding`](./skills/onboarding/SKILL.md) interview: six questions, about ten minutes, and it writes your profile, your first channel and its strategy.

**By hand:**

```bash
python scripts/factory.py init                # asks your name, what you make, your language
python scripts/factory.py channel-add         # asks channel id, name, language, recorded or faceless
# then fill in studio/PROFILE.md, studio/<id>/CHANNEL.md and studio/<id>/STRATEGY.md
python scripts/doctor.py --channel studio/<id>/channel.json
```

To keep the studio somewhere else (another disk, your own private repository), set `CONTENTY_STUDIO` to that folder.

## 4. The everyday loop

Every job starts with strategy, because a well-edited video nobody clicks is wasted work.

```bash
python scripts/factory.py new --channel <id> --topic "Your topic"          # faceless (default)
python scripts/factory.py new --channel <id> --topic "..." --format recorded
```

### Step 1 — Strategy (both formats)

Fill in `00-source/strategy.json` in the job folder:

| Field | What to write |
| :--- | :--- |
| `viewer`, `viewer_problem` | One specific person and what they are stuck on |
| `promise`, `payoff` | What they get, and the concrete thing they leave with |
| `why_watch_now` | Why this is worth their next minutes |
| `hook` | The first sentence they hear |
| `title_candidates`, `title` | At least three different titles, and the one you choose |
| `thumbnail_text`, `thumbnail_concept` | One to four words on the image, and what the image shows |
| `description_opening` | The first two lines of the description |

The `strategy_ok` stage scores the title and the hook, rejects thin answers, copies the chosen title, thumbnail text and description opening into the publish metadata, and seeds `00-source/outline.md`: a beat-by-beat outline to complete before you record or write narration.

### Step 2 — Content

| Format | You provide |
| :--- | :--- |
| `faceless` | `06-metadata/narration.json` — `{"segments": [{"text": "..."}]}`; `03-graphics/slides.json` — `{"slides": [{"headline": "...", "body": "..."}]}`, exactly one slide per segment, same order |
| `recorded` | exactly one video in `01-raw/`. To cut by hand instead of automatic silence removal, save your cut as `02-cut/edit.mp4` |

Finish `07-publish/youtube/metadata.md` (description, chapters).

### Step 3 — Run, watch, approve

```bash
python scripts/factory.py run <job_id>                              # every check up to targets_ok
# watch studio/jobs/<job_id>/05-exports/final.mp4 and the clips listed in 07-publish/artifacts.json
python scripts/factory.py approve <job_id>                          # your sign-off
python scripts/factory.py run <job_id> --stop-at uploaded_private   # private draft on YouTube
python scripts/factory.py archive <job_id>                          # delete intermediates
```

### See it in the browser

```bash
npm run web:install     # once
npm run web             # builds, then serves http://127.0.0.1:4310
```

The local viewer shows the studio, job stages, strategy, outputs by platform, checks, files, the platform table and a command builder. The Files tab opens Markdown and JSON as a preview or raw text. It follows the studio resolution order in [SPEC §8](SPEC.md#8-studio).

### Review a draft

Open a job and choose **Review**. Select **Whole job** to leave a comment before any media exists, or choose a draft. Starting a media note pauses playback and marks the current time. Use **Mark current time** to move it, **Whole file** to clear the anchor, or select a paragraph in a text preview. Select the decision, add your feedback and choose **Save feedback**.

Click a timecode in the history to return to that point in the selected version. **Earlier version** means the original file is no longer current. **Superseded** marks a decision replaced by a later choice. A lost response can be retried with the same submission. Unsaved text survives live refresh while the tab stays open. Save before navigating away.

Feedback stays in the job for your agent's next session. Choosing a cover records a preference and leaves the image files intact. **Accept edit** is editorial only. The panel cannot run commands, start OBS, approve a release or upload files.

### Targets, clips and live

```bash
python scripts/factory.py new --channel <id> --topic "..." --target youtube:long --target youtube:short --target x:clip
# after qc_passed, write 00-source/clips.json (SPEC 9.1: id, start, end, targets, title, caption, why), then:
python scripts/factory.py run <job_id>                              # targets_ok cuts each clip per target
python scripts/factory.py new --channel <id> --topic "..." --format live --target youtube:live
python scripts/factory.py run <job_id> --stop-at live_ready         # pack + thumbnail; stream, put the recording in 01-raw/, rerun
```

Targets are listed in `templates/factory/platforms.json`; the first `--target` is the master (default `youtube:long`). `approve` works only at `targets_ok`.

### Extras

```bash
python scripts/factory.py short <job_id> --start 61.2 --end 118.0   # 9:16 clip from a finished job
python scripts/factory.py status                                    # studio, channels, open jobs
python scripts/factory.py check <job_id>                            # are the recorded results still valid?
```

## 5. When something fails

`factory.py run` stops at the first failing stage and prints the reason with a code in brackets.

| You see | Cause | Do this |
| :--- | :--- | :--- |
| `No studio at ...` | First run | Section 3, "Create your studio" |
| `[STRATEGY_INCOMPLETE]` | Fields in `strategy.json` are empty or too short | Fill the listed fields |
| `[TITLE_WEAK]`, `[HOOK_WEAK]` | The title or hook scored below the bar | Read the listed issues, rewrite, rerun |
| `[TITLE_CANDIDATES_FEW]`, `[TITLE_NOT_CHOSEN]` | Fewer than three titles, or `title` is not one of them | Add candidates, copy one into `title` |
| `[INPUT_MISSING]` | A content file from step 2 is not written yet | Write it, rerun |
| `[SLIDE_SEGMENT_MISMATCH]` | Slide count differs from narration segment count | Make them equal |
| `[NO_TTS_BACKEND]` | No voice engine installed | `pip install -r requirements-tts.txt`, check with `doctor.py --channel` |
| `sample_ok` fails | Slide text overflows its box | Shorten the text; do not shrink fonts |
| `[QC FAIL]` followed by `FAIL: [...]` lines | The final video is outside the channel's format or loudness limits | Fix the input, rerun `--from rendered`; never replace `final.mp4` by hand |
| `[CHECK FAIL] ... rendered=FAIL` | An output was changed after its receipt | Rerun `--from rendered` |
| `[NOT_APPROVED]` | Upload attempted before `approve` | Watch the video, then `factory.py approve` |
| `[CLIPS_MISSING]`, `[CLIP_TOO_LONG]`, `[CLIP_TEXT_TOO_LONG]` | `clips.json` absent, a target has no clip, or a clip breaks the platform limit | Fix `00-source/clips.json`, rerun |
| `[NOT_READY_FOR_APPROVAL]` | `approve` before `targets_ok` | `factory.py run <job_id>` first |
| `[APPROVAL_STALE]` | `07-publish/artifacts.json` changed after approval | Rerun `targets_ok`, watch again, approve again |
| `[UPLOAD_NOT_CONFIGURED]` | Google API packages or OAuth files are missing | Follow `docs/OAUTH_KURULUM.md`; nothing was sent |
| `[TARGET_UNKNOWN]`, `[TARGET_ASPECT_MISMATCH]`, `[TARGET_MASTER_INVALID]`, `[TARGET_EXTRA_INVALID]` | A `--target` is not in `platforms.json`, does not fit the channel's frame, or cannot be used in that position | Pick targets from `templates/factory/platforms.json`; the first is the master |
| `[UPLOAD_OUTCOME_UNKNOWN]` | An earlier upload attempt left no result | Check YouTube Studio; delete `05-exports/upload_attempt.json` only if nothing was uploaded |
| `BLOCKED [CHANNEL_LOCK_PROTECTED]` | An agent tried to edit a channel lock | Intended. Edit it yourself or say `LOCK <channel> <change>` |

After editing an input, rerun from the stage that reads it: `factory.py run <job_id> --from <stage>`. More causes are in [`MEMORY.md`](./MEMORY.md).

## 6. Where everything is

| I want to… | Go to |
| :--- | :--- |
| Set up or change who I am and how I sound | `studio/PROFILE.md` |
| See or change a channel's rules and strategy | `studio/<id>/CHANNEL.md`, `studio/<id>/STRATEGY.md` (free to edit); `studio/<id>/channel.json` (locked) |
| Keep my logo, mascot, intro, channel-only scripts | `studio/<id>/assets/`, `studio/<id>/scripts/` |
| Find my videos | `studio/jobs/<job_id>/05-exports/` |
| Run or understand the pipeline | `scripts/factory.py`, `scripts/factory_flow.py` |
| Use one tool by itself | `python scripts/<tool>.py --help`; catalog in [`ARCHITECTURE.md`](./ARCHITECTURE.md) §4 |
| Learn how to write hooks, titles, narration, slides | `skills/youtube-growth/`, `skills/audio-and-roughcut/`, `skills/faceless-and-shorts/` |
| Set up YouTube upload | [`docs/OAUTH_KURULUM.md`](./docs/OAUTH_KURULUM.md), [`YOUTUBE_API_GUIDE.md`](./YOUTUBE_API_GUIDE.md), [`docs/PUBLISHING_ADAPTERS.md`](./docs/PUBLISHING_ADAPTERS.md) |
| Plan growth, packaging, or a competitor remake | `docs/playbooks/` |
| Change slide or thumbnail design | `templates/carousel/`, `templates/brand-kit/` |
| Read third-party skills on editing, FFmpeg, captions, motion, thumbnails, growth, scripts, social, repurposing, audio | [`skills/_library/README.md`](./skills/_library/README.md) (reference only) |
| Use paid cloud generation (opt-in) | `plugins/contenty-cloud-gen/` |
| Record or stream with OBS | `skills/channel-ops-and-obs/`, `scripts/obs_*.py` |

Environment variables (all optional): `CONTENTY_STUDIO` (studio location), `STUDIO_JOBS` (jobs location only), `KOKORO_URL`, `CHATTERBOX_URL`, `PIPER_BIN`, `PIPER_VOICE_MODEL` (voice engines), `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `GEMINI_API_KEY` (stock footage, images), `PERPLEXITY_API_KEY`, `OPENROUTER_API_KEY` (fact check), `OBS_WEBSOCKET_URL`, `OBS_WEBSOCKET_PASSWORD` (OBS). Put them in `.env`, which is ignored by Git. The YouTube OAuth client secret and per-channel tokens live in `studio/.secrets/`.

## 7. If you are an agent

1. Read [`CLAUDE.md`](./CLAUDE.md) in full before any tool call.
2. Run `python scripts/factory.py status`. If there is no studio or the profile is missing, load [`skills/onboarding`](./skills/onboarding/SKILL.md) and do nothing else first.
3. Read `studio/PROFILE.md`, then the active channel's `CHANNEL.md`, `STRATEGY.md` and `channel.json`, then the active job's `state.json`. One job per session.
4. For production work, open [`skills/studio-router/SKILL.md`](./skills/studio-router/SKILL.md). It names the single skill to load for the current stage.
5. Your creative work is `strategy.json` and the content files in section 4. Everything else is a command.
6. Report a stage as passed only when `factory.py` printed `[PASS]` for it in this session. Say plainly what you did not run.
7. Nothing from `studio/` is ever copied into tracked files, commits, or examples.
