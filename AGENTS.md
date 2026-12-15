# AGENTS.md

**Pointer file. It holds no rules of its own.**

Agent instructions for this repository are in [`CLAUDE.md`](./CLAUDE.md). Read it in full before any tool call, then follow its read order:

| # | File | Content |
| :--- | :--- | :--- |
| 1 | [`CLAUDE.md`](./CLAUDE.md) | Binding rules, operator commands, definition of done |
| 2 | [`START.md`](./START.md) | Orientation: capabilities, everyday commands, failure table, where things are |
| 3 | [`ARCHITECTURE.md`](./ARCHITECTURE.md) | Layout, stage table, script catalog |
| 4 | [`SPEC.md`](./SPEC.md) | Job, input and channel contracts |
| 5 | [`MEMORY.md`](./MEMORY.md) | Known traps |
| 6 | [`PROGRESS.md`](./PROGRESS.md) | Verified and unverified state |
| 7 | [`README.md`](./README.md) | Human-facing overview |

Production entry point: [`skills/studio-router/SKILL.md`](./skills/studio-router/SKILL.md). Command entry point: `python scripts/factory.py --help`.

Do not add rules, status, dates, or checkboxes to this file.
