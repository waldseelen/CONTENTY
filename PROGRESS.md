# PROGRESS.md — CONTENTY

Sole owner of dates, gate results, and session history.

## Gate status (2026-12-15)

| Gate | Command | Result |
| :--- | :--- | :--- |
| Repo hygiene | `npm run check` | PASS — see output below |
| End-to-end | `npm run smoke` | PASS — 17/17 steps: status without a studio, `init`, re-`init` refused, `channel-add` (faceless and recorded), faceless job refused on a recorded channel, `new`, run blocked by `strategy_ok`, empty pack rejected, run to `qc_passed`, receipts, publish blocked before approval, upload stage blocked before approval, `approve`, publish dry-run, `short`, unknown flag rejected |
| Channel-lock hook | `stage_gate.py hook-check` fed PreToolUse JSON | PASS — edit of `studio/<id>/channel.json` exit 2; `CHANNEL.md`, `channel.template.json`, `factory.py channel-add`, `doctor.py --channel` exit 0 |

## Not verified

- Real TTS: no backend is installed on the test machine; the smoke test uses a stub Kokoro HTTP server that returns a tone.
- Speech-recognition check in `audio_ok`: `faster-whisper` is not installed.
- `uploaded_private`: no OAuth client configured; only the blocked path and the dry-run were exercised.
- Recorded flow after the strategy gate was added: last full manual run predates it; the smoke test covers the faceless flow only.
- Interactive prompts of `factory.py init` / `channel-add` (the smoke test passes flags).
- The onboarding skill as a conversation: written, not yet run with a real user.
- HyperFrames motion path, `meditation_loop.py`, `factory.py short --ass`: not run.
- `skills-library/`: pattern-scanned, not read line by line.
- Pre-existing `# type: ignore` comments on optional imports (`audio_verify.py`, `reframe_vertical.py`, `tts_local.py`, `yt_upload.py`): reported, not changed.
- Skills not yet audited command by command: `channel-ops-and-obs`, `youtube-growth`, `thumbnail-factory`, `content-repurpose`, `carousel-and-cards`, `video-motoru`, `gsap-motion`, `sunum-sitesi`, `ajanla-video-kurgu`.

## Session 2026-12-15 — engine / studio split

- Personal material moved out of the tracked tree. `studio/` (ignored) holds `PROFILE.md`, one folder per channel, and `jobs/`. `scripts/studio.py` owns the paths; `CONTENTY_STUDIO` relocates the folder.
- `factory.py init` and `factory.py channel-add` create the studio and channels from `templates/studio/`. `skills/onboarding` is the agent-led interview.
- New first stage `strategy_ok` (`factory_strategy.py`): complete `strategy.json`, three title candidates, title and hook scored, packaging written to `metadata.md`.
- Channel-lock hook now protects any `channel.json`.
- `skills-library/`: 27 third-party skills from skills.sh sources across ten topics, each with its upstream license and source commit; 3 listed by install command only (no license upstream).
- Repository history restarted from a single commit.

### Follow-up, same day

- Secrets resolve inside the studio (`studio/.secrets/`); `yt_upload.py --dry-run` accepted a channel lock with a relative `token_path`.
- Job ids transliterate Turkish and other accented letters instead of dropping them.
- `strategy_ok` also fills the empty description section and seeds `00-source/outline.md`; re-run on a real studio job: PASS.
- `studio.py` treats the engine's parent as the studio when it holds a `.contenty-studio` marker (engine used as a submodule). Not exercised by a test.
- Lock hook accepts the older flat `channels/<id>.json` layout as protected too.
- `npm run check`: PASS (40 Python + 2 MJS, 16 JSON). `npm run smoke`: PASS, 17/17.

## Open

1. A hook that scores in the WEAK band (35-59) still passes; decide after real jobs whether to raise the bar.
2. Strategy thresholds (title 60, hook 35) are first guesses; tune after real jobs.
3. No stage yet produces the thumbnail image or checks the description body; `strategy_ok` covers their text only.
4. Recorded flow needs a smoke-test path.
