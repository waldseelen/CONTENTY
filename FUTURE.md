# CONTENTY product roadmap

The creator leads the story and chooses the cut. A coding agent operates the tools. The local panel shows the work and collects editorial decisions. A creator should be able to finish a video without opening a terminal, a JSON file or a separate editor.

[Engineering queue](docs/ROADMAP.md) · [Live contracts](SPEC.md) · [Verification history](PROGRESS.md)

## To do now

**First delivery — Director panel B.** Extend the existing job view. Let the director review a work in progress before there is a finished master. Play a clip, comment on the current frame, select a thumbnail, mark a favorite, request a change to a paragraph, reject a scene or accept a creative revision. The next agent reads those decisions from the job. The panel cannot execute commands, contact an AI provider, control OBS or grant publishing approval. See the [implementation plan](docs/director-review.md).

**First production proof — one human-voiced explainer.** Use a camera recording or a standalone voice recording, with screen capture as another input. The creator sees the hardest 20–40 seconds before a full render. A useful sample explains a relationship through motion timed to speech. A reference, a graphic or a pause should have a reason to be there. Keep the source and show the revised sample beside the previous one.

**First reliability work.** Exercise recorded and post-stream footage through the full local pipeline. Preserve the mapping between source time, edited time and clip time. Make each review point to one revision. Verify the actual files about to be uploaded against the approval and exclude scheduled publication from the private-only path. See the engineering queue for the order of work.

## Near term

### From idea to recording

- Distinguish initial studio setup from starting a new topic. Reuse the profile and channel. Ask only for missing creative choices. Keep the evolving brief, selected angle, rejected alternatives and reasons with the job.
- Research on request or run an editorial meeting on request. Bring a short list of timely ideas with sources, audience fit, an original angle, visual possibilities and estimated effort. Let the creator select a topic before deep research. Distinguish evidence, attributed opinion and projection.
- Challenge the thesis, build a speaking outline, then draft the full script in the creator's voice. Offer a teleprompter view. Allow an unscripted recording to enter directly.
- Keep creator preferences in the private studio, channel style and reusable scenes within their channel, and one-off directions in their job. Ask before making a correction a durable preference. Load only relevant context.

### Capture and reversible editing

- Audit local skills and upstream licenses before adding tools. Reuse the OBS client, event listener and health checks. Cover Windows, microphone levels, available storage, active scene, separate audio tracks and split files. Recording starts only at the creator's direction.
- Translate spoken production cues into timed notes for retakes, omissions, graphics and short clips. Exclude the cue itself from the proposed cut. Surface ambiguous edits for review.
- Offer the following edit modes per video. Recommend a mode and let the creator choose. Keep every cut reversible and preserve the speaker's meaning in every mode.

| Mode | Editorial scope |
| --- | --- |
| A · Natural | Clear mistakes, retakes and long gaps. Keep spontaneous delivery. |
| B · Professional | Tighten pacing and remove contextual filler while protecting humor and expressive pauses. |
| C · Storytelling | Reorder passages, strengthen the opening and flag missing takes. |
| D · Director | Rebuild the narrative from the usable footage and explain major choices. |

### Visual direction and distribution

- Analyze permitted channel, video or time-range references for pacing, composition, source treatment and visual mechanisms. Build original scenes using the existing diagram and motion skills, local browser rendering and FFmpeg. Check code, asset and model licenses separately. Avoid additional paid services.
- Map each passage to a purpose, source, visual cue, timing and transition. Use real data for real charts. On vague feedback, show a small set of revisions varying one property at a time. Keep approved and rejected examples private.
- Start with frequent sample reviews. The creator may later choose plan review or final-package review. Autonomy never escalates automatically and never authorizes publishing.
- Suggest destinations and quantities. The creator can override them or use an optional channel preset. Support a standalone cut, caption pass, audio cleanup, thumbnail, X post or thread, Instagram carousel, Reel, TikTok, Short or long video without forcing unrelated work. A short can have its own script.
- Show actual production events and outputs in the panel. Summarize decisions and completed work from job files. Do not rely on access to private chats or hidden model reasoning.

## Longer term

- **Director panel C.** After the feedback loop works reliably, add opt-in, narrowly defined local controls for OBS scenes, recording, teleprompter and render management. Show live state and confirm consequential operations. Keep arbitrary shell execution and embedded AI SDKs out of the panel.
- **Voice tools.** Revisit TTS, voice model choice and consent-based voice cloning separately. Keep the existing optional synthesis path isolated. Human narration must work without a TTS service.
- **Optional discovery feeds.** A small opt-in RSS/Atom collector may cache bounded metadata and deduplicate links for named topics without model calls. Launch deeper investigation only on request. Continuous AI monitoring and a comprehensive personal research archive remain outside scope.
- **Learning from results.** Connect user-supplied retention data to scenes and propose changes for the creator to accept. Do not silently rewrite channel rules.

## Boundaries across all horizons

Keep personal content under the ignored studio root. No private studio data in tracked examples or external tool requests. Preserve original media. Prefer local open-source tools and existing AI subscriptions with no mandatory paid APIs. A real upload requires the separate human workflow in [CLAUDE.md](CLAUDE.md). Public release stays with the creator.
