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

- Secrets resolve inside the studio. `yt_upload.py --dry-run --json` against a real MP4 and a lock with a relative `token_path` printed a path under `<studio>/.secrets/`.
- Job ids transliterate Turkish and other accented letters instead of dropping them.
- `strategy_ok` also fills the empty description section and seeds `00-source/outline.md`; re-run on a real studio job: PASS.
- `studio.py` treats the engine's parent as the studio when it holds a `.contenty-studio` marker. Checked by hand in a repository that embeds the engine as a submodule: without the marker the token path resolved inside the submodule, with it at the parent's `.secrets/`. No automated test.
- Lock hook accepts the older flat `channels/<id>.json` layout as protected too.
- `npm run check`: PASS (40 Python + 2 MJS, 16 JSON). `npm run smoke`: PASS, 17/17.

### Follow-up 2, same day

- `qc_passed` renders `07-publish/youtube/thumbnail.png`; the smoke test now requires the file. Both renderers share `browser_path.mjs` (the brand-kit renderer did not find Brave before).
- Turkish hook scoring: viewer address is detected through verb endings, more stake and curiosity stems. Measured on ten hooks: greeting and filler openers 27-35, specific hooks 40-53. Gate raised from 35 to 40.
- `npm run check`: PASS (40 Python + 3 MJS, 16 JSON). `npm run smoke`: PASS, 17/17.
- Not verified: thumbnail upload to YouTube (`yt_upload.py --thumbnail` exists, never run against the API); thumbnail for a `recorded` job.

## Open

1. The hook scorer rewards a sentence only when it shows all five properties at once; ten Turkish test hooks all landed in its WEAK band, good and bad alike. The gate therefore rejects only below 40 and reports the weakest property. Revisit the verdict formula.
2. Strategy thresholds (title 60, hook 40) are first guesses; tune after real jobs.
3. The description body below the opening is not checked. The automatic thumbnail is text over a video frame: a usable default, not a designed image.
4. Recorded flow needs a smoke-test path.
