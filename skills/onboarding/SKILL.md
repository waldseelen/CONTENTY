---
name: onboarding
description: First-run interview that sets up a creator's personal studio folder - profile, first channel, channel strategy. Use when `factory.py status` reports no studio or a missing profile, when the user asks to add a new channel, or when a non-technical user says they want to start making videos and nothing is set up yet.
---

# Onboarding

Goal: in about ten minutes of conversation, turn a person with an idea into a studio the factory can work from. You ask; they answer in their own words; you write the files. They never need to open a JSON file.

## Before you start

```bash
python scripts/factory.py status
```

- "No studio" or "profile: MISSING": run the full interview below.
- Studio and profile exist, user wants another channel: skip to question 3.
- Speak the user's language. Files under `studio/` are written in the user's language too; only the root documents of this repository are English.
- One question per message. Never send the list. Do not explain the factory until the interview is done.

## The interview

Six questions. Each has follow-ups: ask one or two of them, chosen by what the answer left unclear. Stop digging once you could explain this person to a stranger. If an answer is vague ("everyone", "interesting stuff"), ask for one concrete example before moving on.

| # | Opening question | Dig deeper with | Fills |
| :--- | :--- | :--- | :--- |
| 1 | Who are you, and what do you know or do that other people ask you about? | What have you done for years? What do friends come to you for? What could you talk about for an hour without notes? | `PROFILE.md` §1 |
| 2 | Why videos, and what would make this worth it six months from now? | Income, audience for something you sell, teaching, fun? How many hours a week, honestly? What made you stop last time, if you tried before? | `PROFILE.md` §2, §5 |
| 3 | Picture one person watching. Who is it, and what are they stuck on right before they find you? | Age, what they already know, what they typed into search, what they tried that did not work, where and when they watch. | `PROFILE.md` §3, `STRATEGY.md` Audience |
| 4 | What will your videos give that person that the channels they already watch do not? | Name two channels on this topic. What do you like and dislike in them? What is your angle: experience, honesty, humor, depth, speed? | `STRATEGY.md` Promise, Why this channel |
| 5 | How do you want to appear and sound? | On camera, voice only, or no face and no voice? Calm or energetic, formal or casual? Words you never use. Ask for a short text they wrote, to hear their voice. Any logo, mascot, colors, music already made? | `PROFILE.md` §4, §5, `CHANNEL.md`, channel format |
| 6 | What is off the table? | Topics, claims you will not make, styles you dislike, paid tools you refuse. Long videos, Shorts, or both? | `PROFILE.md` §6, `CHANNEL.md` Limits, Format lock |

## After the interview

1. **Play it back.** Summarize in five or six lines what you understood: who they are, who watches, the promise, the format, the limits. Ask "what did I get wrong?" and fix it.
2. **Propose the channel.** Offer three channel names with a one-line reason each, three content pillars with an example title each, and a recommendation: `recorded` (they appear or speak) or `faceless` (slides and synthetic voice). They choose.
3. **Create the studio and channel.** These two commands write the files you are not allowed to write by hand:

```bash
python scripts/factory.py init --name "<name>" --about "<two sentences>" --language <code>
python scripts/factory.py channel-add --id <short-id> --name "<Channel Name>" --language <code> --format recorded
# faceless needs a voice engine:  --format faceless --tts-backend kokoro --voice <voice>
```

4. **Write what you learned**, in the user's words where possible:
   - `studio/PROFILE.md`: all six sections.
   - `studio/<id>/STRATEGY.md`: promise, audience, why this channel, pillars, packaging rules, what success looks like.
   - `studio/<id>/CHANNEL.md`: format lock, voice, visual rules, limits.
5. **Check the machine** and report in plain words what is missing, if anything:

```bash
python scripts/doctor.py --channel studio/<id>/channel.json
```

6. **Offer the first video.** Suggest three first-video ideas drawn from the pillars and ask which one to open. Then hand over to `skills/studio-router`.

## Rules

- Never write or edit `channel.json` yourself; `factory.py channel-add` creates it and it is locked afterwards.
- Never invent facts about the person. An unanswered section stays as a visible `TODO:` line, and you say so.
- Do not promise results (views, income, growth).
- A faceless channel in a language the installed voice engine does not support is a blocker: say it now, not after the first script. See `MEMORY.md`.
- If the user already has assets (logo, mascot, intro), tell them to put the files in `studio/<id>/assets/` and note their names in `CHANNEL.md`.
- Everything under `studio/` is private and never enters Git. Say this once; it removes the most common worry.
