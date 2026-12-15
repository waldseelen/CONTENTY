# ROADMAP — what exists, what is next

Use the [master plan](../plan.md#part-xviii--development-roadmap) for approved phase order and [FUTURE.md](../FUTURE.md) for product horizons. This queue breaks phases into engineering tasks. Rules live in `CLAUDE.md`, contracts in `SPEC.md` and verification in `PROGRESS.md`. Move completed tasks to Built and record evidence in the same change.

How to take an item: read `CLAUDE.md` in full, read the contract sections named in the item, state the acceptance check before you write code, and stop when it passes. One item per session. Never touch `studio/` or any `channel.json`.

## 1. Built

| Area | What works | Where |
| :--- | :--- | :--- |
| Engine / studio split | Personal material lives in a Git-ignored `studio/` (profile, one folder per channel, jobs, secrets); the engine reads it | `scripts/studio.py`, `SPEC.md` 8 |
| Onboarding | Six-question interview that writes profile, channel and channel strategy; terminal twin `factory.py init` / `channel-add` | `skills/onboarding`, `templates/studio/` |
| Strategy gate | No production before viewer, promise, hook, three title candidates and thumbnail idea are written and scored; seeds an outline and the description opening | `scripts/factory_strategy.py` |
| Stage flows | `faceless`, `recorded`, `live`; one receipt with SHA-256 per stage; order owned by one file | `templates/factory/flows.json`, `scripts/factory_flow.py`, `scripts/stage_gate.py` |
| Sources and targets | One job, many outputs: `--target <platform>:<format>`; platform limits in one table; clips cut per target, reframed only when the target is vertical | `templates/factory/platforms.json`, `scripts/factory_targets.py`, `SPEC.md` 9 |
| Artifact list | Every deliverable of a job in `07-publish/artifacts.json` | `SPEC.md` 9.2 |
| Approval and upload safety | Human approval tied to the artifact list; private-only upload; no blind retry | `SPEC.md` 9.3 |
| Thumbnail | Rendered at `qc_passed` from the approved text over a frame or a supplied background | `scripts/render_brand_kit.mjs` |
| Viewer | Local studio and jobs, channel, platform table, command builder and file previews | `web/`, `SPEC.md` 10 |
| Director panel B | Revision-specific editorial feedback and next-session handoff | [Review plan](director-review.md), `SPEC.md` 10.1, `tests/review.mjs` |
| Gates | `npm run check`, `npm run smoke` | `scripts/check_repo.py`, `tests/smoke.py` |

## 2. Engineering tasks by dependency

Start [phase 1](../plan.md#88-phase-1--engine-reliability-and-capability-audit) with 2.2. Verify actual upload payloads against approval, remove scheduling from the private-only path and audit capabilities, licenses and Windows support. Run 2.1 with a separate authorized recording when available. Tasks 2.3–2.6 and 2.8 belong to distribution, 2.7 to the expanded panel. Follow the master plan for intervening phases.

### 2.1 Run one real recorded video end to end
- **Why:** the `recorded` flow has never run on real footage since the strategy and targets stages were added. Everything below builds on it.
- **Change:** none planned. Run the open job with a real recording; fix only what breaks.
- **Check:** `factory.py run <job>` reaches `targets_ok`, `factory.py check <job>` exits 0, the viewer plays the master. Write every friction point into `MEMORY.md`.

### 2.2 Recorded and live paths in the smoke test
- **Why:** smoke covers `faceless` to `targets_ok` and `live` only to `live_ready`.
- **Change:** generate a short synthetic clip with FFmpeg, run a `recorded` job and a `live` job through `targets_ok`.
- **Check:** `npm run smoke` passes with the new steps; runtime stays under five minutes.

### 2.3 Clip-only job (cut an existing video without a master render)
- **Why:** cutting a moment out of a finished video must not require re-rendering it, and must not force a vertical frame.
- **Change:** a source kind whose flow is `data_ok → targets_ok`: the file in `01-raw/` is the master as-is; `clips.json` and targets work as today. Add the flow to `flows.json`; no new renderer.
- **Check:** smoke: one horizontal file in, an `x:clip` out with the same frame size, `artifacts.json` lists it.

### 2.4 Scored clip proposals
- **Why:** `clips.json` is written by hand. Picking moments is the slowest step of repurposing.
- **Change:** a script that reads the word-timed transcript, scores overlapping windows, snaps cuts to word boundaries, removes overlaps, and writes a *proposal* file with a `why` per clip. The human or agent copies accepted clips into `clips.json`. Local heuristics first; no paid API.
- **Check:** on a transcript fixture it proposes non-overlapping clips inside every target's `max_seconds`; a unit-style step in smoke.

### 2.5 Subject-aware vertical reframing
- **Why:** only `blur_pad` has run. Talking-head footage needs the frame to follow the speaker.
- **Change:** verify `reframe_vertical.py --mode track` with its optional packages; let a clip in `clips.json` choose `reframe` (`blur_pad` default). Write the chosen layout next to the clip so captions can avoid it.
- **Check:** a test clip with a face stays centred; `doctor.py` reports the optional packages.

### 2.6 Captions with platform safe zones
- **Why:** `platforms.json` has `safe_zone` values that nothing uses, and they are estimates (`measured: false`).
- **Change:** burn captions on vertical clips inside the target's safe zone; measure the zones on real uploads and set `measured: true`.
- **Check:** a rendered short has no caption pixel inside the reserved bands (checked on a frame).

### 2.7 Viewer: readiness and review aids
- **Why:** the viewer shows results but not whether the machine is ready, nor what the human should check.
- **Change (read-only, in order):** a Readiness page fed by a `doctor.py --json` report file the engine writes; a per-clip checklist on Outputs (limits met, caption length, duration); search and sort on the jobs table.
- **Check:** `tsc --noEmit`, `next build`, screenshots in both colour modes at 1440 and 390 px.

### 2.8 Verify platform limits
- **Why:** Instagram and X rows are `confidence: low`; public sources disagree.
- **Change:** check each platform's own help pages, update `platforms.json` with the source in `note`, raise `confidence`.
- **Check:** every row has `confidence: high` or a note explaining why not.

## 3. Later

- **Livestream:** scene checklist for OBS, chapter markers from the stream, automatic handover of the recording into a clip-only job.
- **Feedback loop:** read published results back (views, retention) into the channel's `STRATEGY.md` as human-approved learnings; tune the strategy thresholds from them.
- **Hook scorer:** its verdict requires all five properties in one sentence, so good hooks land in the WEAK band; revisit the formula with real data.
- **More uploaders:** only YouTube uploads (private). Others are packs for manual upload; add an uploader only where an official API allows private or draft posts.
- **Packaging the viewer:** a single command that installs, builds and opens it; later a desktop wrapper if non-technical users need it.
- **Studio repositories:** a studio kept in its own private repository with the engine as a submodule (marker file `.contenty-studio`) is supported by path resolution only; give it a documented setup and a test.

## 4. Not planned

- An embedded agent or chat. External agents consume the editorial records from the job.
- A database. Files in the studio remain the single source of truth.
- Automatic public publishing, scheduled or otherwise.
- Paid media services as a default path.
