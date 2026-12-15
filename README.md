<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/logo-light.svg">
  <img alt="CONTENTY — Open-Source COPE Content Factory" src="./assets/logo-light.svg" width="420">
</picture>

<br/>

**Type a topic. Get a finished, quality-checked video. Nothing uploads until you say so.**

A video factory that runs on your own machine: slides, voice, captions, Shorts and the YouTube draft, driven by one command or by your coding agent.

[![License: MIT](https://img.shields.io/badge/License-MIT-111318.svg?style=flat-square)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-111318.svg?style=flat-square)](#requirements)
[![Node.js 18+](https://img.shields.io/badge/Node.js-18%2B-111318.svg?style=flat-square)](#requirements)
[![Local first](https://img.shields.io/badge/Runs-on%20your%20machine-FF4D2E.svg?style=flat-square)](./ARCHITECTURE.md)

[Start here](./START.md) · [How it works](./ARCHITECTURE.md) · [For agents](./CLAUDE.md) · [Skills library](./skills/_library/README.md)

</div>

---

```bash
python scripts/factory.py new --channel <your-channel> --topic "Three sourdough mistakes"
# write the strategy, the narration and the slide text
python scripts/factory.py run <job_id>
```

```text
[PASS] strategy_ok
[PASS] data_ok
[PASS] audio_ok
[PASS] sample_ok
[PASS] rendered
[PASS] qc_passed
[PASS] targets_ok
[RUN OK] <job_id>: now at targets_ok (next: uploaded_private)
```

That is a mastered `final.mp4` with every check recorded. Upload is a separate step that refuses to run until you approve the video, and it only ever creates a **private** draft.

## Why it exists

Most "AI video" tools are a subscription, a black box, or both. Running several channels by hand means the same forty small steps every time, and the one you forget is the one that ruins the upload: audio too quiet, a caption cut off, a slide whose text overflows.

CONTENTY turns those steps into checks that a script runs and a file proves.

| | |
| :--- | :--- |
| **One command** | `factory.py` opens the job, runs each stage in order and stops at the first failure with the reason. |
| **Proof, not promises** | Every passed stage leaves a receipt with a file hash. Change the video afterwards and the receipt no longer matches. |
| **You hold the publish key** | Two switches guard upload: all quality reports passed, and you approved. An agent cannot flip the second one. |
| **Strategy before editing** | A job cannot start production until its viewer, promise, hook, title and thumbnail idea are written and scored. |
| **Many channels, one engine** | Each channel is a folder that locks its voice, loudness, resolution and brand. Videos stay consistent without you remembering the settings. |
| **Your content stays yours** | Profile, channels, assets and videos live in a private `studio/` folder that never enters this repository. |
| **Yours to run** | Python, Node, FFmpeg and a browser. No account, no required API key, no paid media service. |
| **Built for agents** | Claude Code, Codex and similar tools get rules, a router skill and an orientation file, so they write the script and leave the mechanics to the factory. |

## What you can make

- **Faceless videos**: slides, a local synthetic voice and optional music, assembled so each slide lasts exactly as long as its narration.
- **Videos from your recordings**: silence removed, loudness mastered, quality checked. Cut by hand when you prefer.
- **Shorts**: a 9:16 clip from any finished job, cut on word boundaries, with burned-in captions.
- **Captions and chapters**: SRT for long videos, karaoke-style ASS for vertical ones, chapter lists validated against YouTube's rules.
- **Thumbnails, banners, carousels, X cards**: rendered from HTML templates with your channel's colors and fonts.
- **Hours-long ambient videos**: seamless loops for sleep and focus channels.

What has been verified on a real run, and what has not, is listed in [`PROGRESS.md`](./PROGRESS.md).

> **New here?** [`START.md`](./START.md) walks through setup, the everyday commands and what to do when a step fails.

## Requirements

- Python 3.11+, Node.js 18+, FFmpeg + FFprobe on `PATH`, a Chromium-family browser (Chrome, Edge, Brave)
- Optional: a TTS backend (`requirements-tts.txt`), `faster-whisper` (captions, speech check), OBS Studio, YouTube OAuth client

```bash
npm install
python -m pip install -r requirements.txt
npm run check      # repo hygiene
npm run smoke      # end-to-end proof with a stub voice
python scripts/doctor.py --channel studio/<id>/channel.json
```

Per-OS system packages: [`installs.md`](./installs.md). Windows one-shot: `scripts/bootstrap.ps1`.

## Your studio

Everything personal lives in `studio/`, which Git ignores: your profile, one folder per channel, your videos. The engine reads it like a config file, so you can pull updates without touching your work, and your content never ends up in this repository.

```bash
python scripts/factory.py init            # who you are
python scripts/factory.py channel-add     # your first channel
```

Or open the folder in Claude Code and say "set me up": the onboarding interview asks six questions and writes the profile, the channel and its strategy for you.

## Make a video

```bash
python scripts/factory.py new --channel <id> --topic "Three sourdough mistakes"        # slides + voice
python scripts/factory.py new --channel <id> --topic "Stream recap" --format recorded
```

1. **Strategy first.** Fill in `00-source/strategy.json`: the viewer, the promise, the hook, three title candidates, the thumbnail idea. The first stage scores them and will not let a weak package through.
2. **Content.** Faceless: `narration.json` and `slides.json`, one slide per segment. Recorded: drop one video into `01-raw/`.
3. **Run.**

```bash
python scripts/factory.py run <job_id>                              # every check up to targets_ok
python scripts/factory.py approve <job_id>                          # after you watched final.mp4
python scripts/factory.py run <job_id> --stop-at uploaded_private   # private draft on YouTube
python scripts/factory.py short <job_id> --start 61.2 --end 118.0   # 9:16 clip
```

Run `npm run web:install` once and then `npm run web`. Open [the local studio](http://127.0.0.1:4310) to inspect jobs, outputs and checks. [Review a draft](START.md#review-a-draft) to leave timed feedback, mark paragraphs or select a cover for your agent. Publication stays a separate human action.

The full walkthrough, with every file format and a failure table, is in [`START.md`](./START.md).

## Individual tools

Every script works standalone (`--help` on each). The ones you will reach for:

| Need | Command |
| :--- | :--- |
| Loudness master / burn captions | `python scripts/finalize.py in.mp4 out.mp4 --profile youtube [--ass subs.ass]` |
| Transcript with word timings | `python scripts/transcribe.py in.mp4 name --outdir <dir> --words` |
| SRT / karaoke ASS / chapter check | `python scripts/caption_and_chapters.py name_timed.json --srt out.srt` |
| Slides, carousel, X cards | `node scripts/render_carousel.mjs spec.json --out <dir> --format carousel-4x5` |
| Local TTS | `python scripts/tts_local.py narration.json --outdir <dir> --channel studio/<id>/channel.json` |
| Stock B-roll with license log | `python scripts/broll.py --query "circuit board macro" --out <dir> --sources sources.json` |
| Thumbnail / brand kit | `python scripts/gen_image.py ...` then `node scripts/render_brand_kit.mjs ...` |
| A/V quality gate | `python scripts/qc_gate.py final.mp4 --profile youtube --out-report qc_video.json` |
| Hours-long ambient loop | `python scripts/meditation_loop.py --help` |

## Agent use

`python scripts/install_plugin.py claude` (or `antigravity`) links `skills/`. Agents start at [`CLAUDE.md`](./CLAUDE.md) and [`skills/studio-router/SKILL.md`](./skills/studio-router/SKILL.md). Paid cloud generation skills are opt-in under `plugins/contenty-cloud-gen/`.

## Documents

| File | Purpose |
| :--- | :--- |
| [`START.md`](./START.md) | Orientation for people and agents: capabilities, everyday loop, failure table, map of the repository |
| [`CLAUDE.md`](./CLAUDE.md) | Binding rules for agents, operator commands, definition of done |
| [`ARCHITECTURE.md`](./ARCHITECTURE.md) | Design principles, job lifecycle, catalog of every script and skill |
| [`SPEC.md`](./SPEC.md) | Job folder, input files, channel lock, exit codes |
| [`MEMORY.md`](./MEMORY.md) | Traps that are not obvious from the code |
| [`PROGRESS.md`](./PROGRESS.md) | What was verified, what was not, session history |

Further guides: [`docs/PUBLISHING_ADAPTERS.md`](./docs/PUBLISHING_ADAPTERS.md) · [`YOUTUBE_API_GUIDE.md`](./YOUTUBE_API_GUIDE.md) · [`docs/OAUTH_KURULUM.md`](./docs/OAUTH_KURULUM.md) · [`docs/playbooks/`](./docs/playbooks/)

## License

[MIT](./LICENSE)
