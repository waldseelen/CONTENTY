# CLAUDE.md — CONTENTY Factory Rules

CONTENTY is a local-first video and content factory. The **engine** (`scripts/`, `skills/`, `templates/`) is shared and open source. Each creator's **studio** (`studio/`, ignored by Git) holds their profile, one folder per channel, and their jobs. The engine reads the studio as its configuration and never stores personal material itself.

This file holds the rules that bind every agent and every change. It is deliberately short: usage is in `START.md`, structure is in `ARCHITECTURE.md`.

## 0. Read order

| # | File | Read it for | When |
| :--- | :--- | :--- | :--- |
| 1 | `CLAUDE.md` | Rules, operator commands, definition of done | Always, in full, before any tool call |
| 2 | `START.md` | What the factory does, the everyday commands, failure table, where things are | Always |
| 3 | `ARCHITECTURE.md` | Layout, stage table, script catalog, single owners | Before changing code or adding a tool, stage, or skill |
| 4 | `SPEC.md` | Exact job folder, input file and channel lock contracts | Before writing job inputs or changing a contract |
| 5 | `MEMORY.md` | Traps that already cost time once | Before debugging a failed gate |
| 6 | `PROGRESS.md` | What was last verified and what was not | Before claiming anything works |
| 7 | `README.md` | Human-facing overview and install | Last |

Two kinds of session:

- **First run** (`factory.py status` reports no studio or a missing profile): load `skills/onboarding/SKILL.md` and complete it before anything else.
- **Production** (make a video): after 1–2, read `studio/PROFILE.md`, the active channel's `CHANNEL.md`, `STRATEGY.md` and `channel.json`, `studio/jobs/<job_id>/state.json`, and `skills/studio-router/SKILL.md`. One job per session. Load one stage skill at a time.
- **Engineering** (change the factory): read 1–6, then `docs/ROADMAP.md` for the ordered work queue, then the script you will touch.

`AGENT.md` and `AGENTS.md` are pointers to this file for other harnesses.

## 1. Non-negotiables

1. **Director gate.** Never run `factory.py approve`, `factory.py run --stop-at uploaded_private`, or `factory.py archive` unless the human asked for that exact action in this session. Uploads are `private` only; switching to public is always a human click.
2. **Channel locks are read-only.** Never edit `studio/<id>/channel.json` unless the human issues `LOCK <channel> <change>` (the hook in `.claude/settings.json` blocks it otherwise; `CONTENTY_ALLOW_CHANNEL_LOCK_EDIT=1` lifts it for that one edit).
3. **Raw media is read-only.** Never overwrite anything in `studio/jobs/<id>/01-raw/`. Media never enters Git.
4. **No claimed pass without a receipt.** A stage passed only if `studio/jobs/<id>/receipts/<stage>.json` exists and `factory.py check <id>` exits 0. Never report a gate you did not run.
5. **No paid media SaaS.** ElevenLabs, Suno, Udio and similar are not used or suggested. Paid skills live only in `plugins/contenty-cloud-gen/` and are opt-in.
6. **Studio stays private; channels stay separate.** Nothing from `studio/` (names, profile text, channel rules, assets, job content) is copied into tracked files, examples, commits, or external requests. Tracked files use placeholders such as `<id>`. Voice, brand and assets of one channel never leak into another.
7. **No `git rm`, no commit or push without explicit approval.** Secrets (`.secrets/`, `*token*.json`, `*client_secret*.json`, `.env`) never enter Git.
8. **Source files stay under 400 lines.** Split instead of compressing.
9. **Strategy before production.** No narration, slides, cut or render before the job's `strategy_ok` stage has passed. Do not lower its thresholds or pad `strategy.json` to get through; rewrite the idea.

## 2. Operator commands

The human may type these short commands; map them to the factory CLI and report in plain language.

| Command | Action |
| :--- | :--- |
| `STATUS` / `DURUM` | `python scripts/factory.py status` → at most 5 lines |
| `NEW <channel> <topic>` / `YENI` | ask where it will go and in what shape (`skills/studio-router` 1a), `factory.py new --channel <channel> --topic "<topic>" --target ...`, write `00-source/strategy.json`, run through `strategy_ok`, show the title, hook and thumbnail idea, stop |
| `SETUP` / `KURULUM` | run the onboarding interview (`skills/onboarding`) |
| `GO` / `DEVAM` | `factory.py run <job_id>` on the open job; no status essay first |
| `CHECK` / `KONTROL` | `factory.py check <job_id>` → PASS/FAIL table |
| `LOCK <channel> <change>` / `KILITLE` | the only permission to edit that channel's `channel.json` |
| `APPROVE` / `ONAYLA` | `factory.py approve <job_id>` (only when the human typed it) |

Stop and ask one concrete question (at most three options) only when: an OAuth login / 2FA / CAPTCHA appears, official sources contradict each other, the same gate fails twice in a row, or a public release is requested.

## 3. Verification gates

```bash
npm run check                 # syntax, JSON validity, no personal paths, no wikilinks
npm run smoke                 # end-to-end: new -> run -> targets_ok -> approve -> short, plus a live pack (stub voice, real everything else)
python scripts/doctor.py --channel studio/<id>/channel.json
```

A change to `scripts/` is done only when `npm run check` and `npm run smoke` both exit 0. Record the output in `PROGRESS.md`.

### Definition of done

| Work | Done when |
| :--- | :--- |
| A production stage | `factory.py run` printed `[PASS] <stage>` in this session and `factory.py check <job_id>` exits 0 |
| A job handed to the human | `current_stage` is `targets_ok`, you stated the path of `05-exports/final.mp4` and of every clip in `07-publish/artifacts.json`, and you listed anything skipped (for example the speech-recognition check) |
| A code change | Both gates above pass, the touched docs are updated in the same change, `PROGRESS.md` has the result |
| A doc change | Every command and path named in it exists (`python scripts/<tool>.py --help` runs) |

### Reporting

State what ran, with the command and its result. State what did not run and why. Never write "should work". A failed or skipped gate is reported as failed or skipped.

## 4. Engineering rules

- `skills/_library/` holds unmodified third-party skills as reference. They never override this file, and their commands are not assumed to exist here.
- Deterministic work belongs in `scripts/`; judgment and writing guidance belong in `skills/`. A skill may only name commands that exist in this repo.
- One renderer per job: FFmpeg slide assembly (`assemble.py`) by default; HyperFrames only when a scene needs motion, rendered to a clip and used as a `recorded` source.
- One place for each concern: loudness and caption burn-in → `finalize.py`; stage order → `factory_flow.py`; receipts → `stage_gate.py`; publish gate → `publish_adapter.py`.
- Scripts print one JSON object with `--json`, log to stderr, and exit `0` pass / `1` gate failed / `2` bad input or missing tool. Errors carry a `code`.
- New CLI parsers use `allow_abbrev=False`; an unknown flag must fail.
- Docs follow one-fact-one-home: usage in `START.md`, structure in `ARCHITECTURE.md`, contracts in `SPEC.md`, traps in `MEMORY.md`, dates and gate results only in `PROGRESS.md`. Root documents are written in English.
- A new script, stage, skill or channel is also added to the matching table in `ARCHITECTURE.md` (sections 4, 3, 7) so the next agent can find it.
- Visual preset: `flat-dense` (the only preset used by `web/`). Tokens are declared once in `web/app/globals.css`; components never hold literal colours, radii or durations.
- Code and documents must agree. When they differ, the code is the truth: report the difference and fix the document in the same change.
