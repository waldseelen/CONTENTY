# PROGRESS.md — CONTENTY

Sole owner of dates, gate results, and session history.

## 2026-12-15 — Director panel B and master handoff

Scope: [plan.md](plan.md) §§63–73 and 87. The first handoff listed the original failures. Use this entry for the verified state. The next engineering item is [recorded and live smoke coverage](docs/ROADMAP.md#22-recorded-and-live-paths-in-the-smoke-test).

- Baseline: `node tests/review.mjs` exited 1 at the intentionally disabled whole-job selector. The next regression reproduced a lost-response replay returning STALE after media replacement. Both have regression coverage.
- Delivery: the existing job page now accepts job, file, time and paragraph feedback. Saved review JSON is immutable. The next-session procedure is in `skills/studio-router/SKILL.md`. No external agent is started by the panel.
- `npm --prefix web run typecheck` exited 0. `npm --prefix web run build` exited 0 with no tracing warnings after scoping directory access. The initial build had three warnings. Inspected 12 build traces with 2,233 entries and found zero studio, secret or scratch paths.
- `node tests/review.mjs` exited 0. Browser evidence includes whole-job notes, anchor seek/reload, simultaneous duplicate requests, mismatched bodies, a deliberately dropped response, explicit retry, replacement media, stale and superseded decisions, Turkish file names, malformed records, 110-entry history, cover retention, junction and non-directory refusal, mismatched identity, cross-tab and mobile writes, retention after a separate server process restart and the 4,096-record limit. Simulated EACCES and delayed unlink deliberately log warnings. The original media, publication manifest and job state remained unchanged.
- Flat-dense review inspected at 390 and 1440 pixels in light and dark modes. Browser tests checked layout overflow, keyboard focus and reduced motion. A local clean clone with the pending ignore rule and job page overlaid showed the page to Git and ignored three unrelated/private media probes. The page remains uncommitted.
- `npm run check` exited 0 with `CHECK PASS: 41 Python + 3 MJS scripts checked, 0 .sh scripts, LICENSE ok, 0 wikilinks, 0 personal paths, 18 JSON files valid.` `npm run smoke` exited 0 with `SMOKE PASS` (30 checks). `git diff --check` exited 0. Git reported line-ending conversion notices.
- Limits: the engine smoke test uses a synthetic voice fixture and the live path ends at live_ready. No actual recording, external-agent editing session, speech recognition, live OBS connection, OAuth upload, public release or creator pilot was tested. Independent review raised record-capacity and post-link cleanup issues. Fixes preserve readable history at capacity and the success response after publication of a feedback record.

## Earlier gate status (2026-12-15)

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
- `skills/_library/`: pattern-scanned, not read line by line.
- Pre-existing `# type: ignore` comments on optional imports (`audio_verify.py`, `reframe_vertical.py`, `tts_local.py`, `yt_upload.py`): reported, not changed.
- Skills not yet audited command by command: `channel-ops-and-obs`, `youtube-growth`, `thumbnail-factory`, `content-repurpose`, `carousel-and-cards`, `video-motoru`, `gsap-motion`, `sunum-sitesi`, `ajanla-video-kurgu`.

## Session 2026-12-15 — skill library moved under skills/

- `skills-library/` moved to `skills/_library/` (234 files, contents unchanged except two relative links in its `README.md`). Paths updated in `check_repo.py`, `ARCHITECTURE.md`, `CLAUDE.md`, `README.md`, `START.md`.
- Evidence: `npm run check` PASS (40 Python + 3 MJS scripts, 0 wikilinks, 0 personal paths, 16 JSON files); `npm run smoke` SMOKE PASS, exit 0.
- Gap: `install_plugin.py antigravity` links all of `skills/`, so it would now include `_library`. Left unchanged at the operator's request; not run.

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

## Session 2026-12-15 — sources, targets, viewer

- Contract: `SPEC.md` 9 (source + targets, `clips.json`, `targets_ok`, `artifacts.json`, approval tied to the artifact list, upload safety, live source) and 10 (viewer). Stage order moved to `templates/factory/flows.json`; platform limits to `templates/factory/platforms.json`.
- Engine: `factory_targets.py`; `factory.py new --target`, `--format live`; default `run` stops at `targets_ok`; `approve` requires `targets_ok`.
- Viewer: `web/` (Next.js, read-only, 127.0.0.1:4310, preset `flat-dense`).
- `npm run check`: PASS (41 Python + 3 MJS, 18 JSON). `npm run smoke`: PASS, 30 steps, including three targets from one job (`x:clip` stays horizontal, `youtube:short` is vertical), `CLIPS_MISSING`, approval refused before `targets_ok`, `APPROVAL_STALE`, `UPLOAD_OUTCOME_UNKNOWN`, and a live job to `live_ready`.
- Viewer: `tsc --noEmit` and `next build` clean. Against a kept smoke studio every screen returned 200 with no console error; the studio, job overview and outputs (light) screenshots were looked at. In a headless browser the master video played (1.46 s after 1.5 s) and a seek to 5 s landed. A command emitted by the `/new` builder (three targets) and a live one were run against the smoke studio and opened jobs. Against the real studio the job, strategy and builder pages were looked at with a job that has no `targets` or `flow`. Media route traversal and `.secrets` refusals: agent-run curl checks, not repeated by hand.
- Viewer file reader: a Markdown file opened in preview and raw, a JSON file in preview, and a `../` path was refused with `PATH_INVALID` (headless browser against the real studio, no console error). Notes in `00-source/` are linked from the overview.
- Work queue written to `docs/ROADMAP.md`.
- A job opened before this contract (no `targets`, no `flow`) still passes `status` and `check` with its `state.json` byte-identical.

Not verified in this session:

- `reframe_vertical.py --mode track` (face tracking); only `blur_pad` ran.
- A `recorded` or `live` job past `live_ready` with a real recording; clips cut from a recorded master.
- Platform limits marked `confidence: low` in `platforms.json` (Instagram, X): public sources disagree.
- Viewer: keyboard focus order, reduced motion, 390 px width and React Strict Mode were not checked by hand; `$STUDIO_JOBS` relocation is not supported by the viewer.
- `UPLOAD_NOT_CONFIGURED` path has no test.

## Open

1. The hook scorer rewards a sentence only when it shows all five properties at once; ten Turkish test hooks all landed in its WEAK band, good and bad alike. The gate therefore rejects only below 40 and reports the weakest property. Revisit the verdict formula.
2. Strategy thresholds (title 60, hook 40) are first guesses; tune after real jobs.
3. The description body below the opening is not checked. The automatic thumbnail is text over a video frame: a usable default, not a designed image.
4. Recorded flow needs a smoke-test path.
5. Clip selection is manual (`clips.json` written by the agent or human); no scored proposal step yet.
6. Only YouTube has an uploader; every other target is a pack for manual upload.
