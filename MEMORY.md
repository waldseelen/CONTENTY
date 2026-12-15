# MEMORY.md — Durable Traps

1. **Slides and narration change together.** `03-graphics/slides.json` and `06-metadata/narration.json` are 1:1 by index. Editing one without the other fails `data_ok`, or worse, shifts every later slide against its voice line.
2. **Dark slides look like "black video" to FFmpeg.** `blackdetect` and `freezedetect` flag any held dark slide, so `factory_flow.py` passes `--skip-visual-scan` for `faceless` jobs. Do not remove that flag to "tighten QC"; the gate becomes unpassable.
3. **Digital silence fails QC.** `qc_gate.py` treats 0.35 s at -80 dBFS as an audio dropout. `assemble.py` mixes low pink-noise room tone under the voice for this reason; padding with pure silence reintroduces the failure.
4. **Raw TTS never meets the loudness gate.** `audio_verify.py` checks every segment against the channel LUFS range, so segments are mastered by `finalize.normalize` (`04-audio/tts-raw/` → `04-audio/tts/`) before verification. Pointing `audio_verify.py` at `tts-raw/` always fails.
5. **`argparse` prefix matching hides typos.** `transcribe.py --out x.json` used to expand to `--outdir` and create a folder named `x.json`. Parsers use `allow_abbrev=False`; keep it on new scripts.
6. **Subtitle filters break on Windows drive colons.** `finalize.py` runs FFmpeg with the subtitle's folder as cwd and a bare filename. Passing an absolute `C:\...` path into `subtitles=` fails or silently renders nothing.
7. **QC report filenames are matched by substring.** `build_publish_pack.py` treats any `05-exports/*.json` whose name contains `qc` as a QC report. Name unrelated reports without `qc` (shorts use `short-NN.report.json`).
8. **`build_publish_pack.py` must run twice around `social_qc.py`.** The pack has to exist for `social_qc` to inspect it, and the manifest only learns the social result on the next build.
9. **The channel-lock hook matches paths, not intent.** `stage_gate.py hook-check` blocks any write whose path looks like `studio/<id>/channel.json`. Other files under `studio/<id>/` are free to edit.
10. **Receipts store absolute artifact paths.** Moving a job folder (or changing `$CONTENTY_STUDIO` / `$STUDIO_JOBS`) makes `factory.py check` fail with `ARTIFACT_MISSING`; rerun the stages instead of editing receipts.
11. **Chatterbox is retired upstream; Kokoro has no Turkish voice.** `tts_local.py --backend auto` no longer falls back to Chatterbox. A Turkish channel needs an explicit, license-checked backend decision before its first job.
12. **Piper voices carry their own licenses.** `tr_TR-dfki-medium` is CC BY-NC-SA 4.0; it cannot be used on a monetized channel.
13. **Multi-hour renders.** Never push an 8-hour ambient video through the slide pipeline or at 60 fps; use `meditation_loop.py` (low fps, crossfaded loop) or the render takes hours and fills the disk.
14. **Early YouTube edits reset discovery.** Do not change title/thumbnail in the first two to three weeks, and do not open your own fresh upload and bounce after seconds.
15. **OAuth consent in "Testing" mode expires refresh tokens weekly.** Publish the consent screen to Production (see `docs/OAUTH_KURULUM.md`), or uploads start failing after seven days.
16. **Hand-replacing `05-exports/final.mp4` breaks the receipt chain.** `factory.py check` compares artifact hashes; put manual cuts in `02-cut/edit.mp4` and rerun `--from rendered` instead.
17. **Scorers are heuristics, not judges.** `yt_title_lint.py` and `yt_hookscore.py` count patterns (numbers, direct address, length). A title can pass and still be dull. The gate removes the worst packaging; the human still chooses.
18. **`studio/` is ignored, so Git will not warn you.** Personal files copied anywhere else in the repository are tracked. Keep channel assets inside `studio/<id>/`; check `git status` before every commit.
19. **The channel-lock hook blocks every file named `channel.json`.** Create channels with `factory.py channel-add`; the skeleton in `templates/studio/` is deliberately named `channel.template.json`.
