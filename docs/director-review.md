# Director review implementation plan

**Goal** — The creator can leave precise feedback on a draft in the existing job page. The next agent can act on it without asking the creator to locate files or repeat decisions.

**Architecture** — Next.js renders an inventory of reviewable revisions. One server action stores immutable job-local decisions. The production agent reads them at the start of a session. Keep the rest of the viewer read-only.

**Tech stack** — Existing TypeScript, React, Node filesystem APIs and Playwright. No new packages.

**Design** — [Director panel B](../FUTURE.md). Live contract belongs in [SPEC §10](../SPEC.md#10-viewer-web).

## Global constraints

Use the existing job route and flat-dense tokens. Support early jobs without a publish manifest. Keep browser requests on the loopback origin. No shell, provider SDK, OBS control, database, publication action or approval mutation. Keep work scoped to one job. Never open the creator's actual studio during automated tests. The primary agent implements and read-only reviewers check the result.

## Review focus

| Case | Expected behavior |
| --- | --- |
| Duplicate click or lost response | A stable submission ID creates one file. Reuse with different content fails. |
| New render at the same path | Preserve earlier feedback and prevent silent transfer to new footage. |
| Job with only text | Support paragraph feedback and a general job note. |
| Changed thumbnail choice | Preserve the history and identify the most recent selection. |
| Stale UI, unsafe directory or unreadable feedback | Show the conflict or warning. Preserve the draft and refuse unsafe writes. |

## Task 1 — Close the loop from review to the next session

1. Add an isolated fixture in `tests/review.mjs`. Run `npm --prefix web run build` and `node tests/review.mjs`. Establish that Review is absent before introducing it. Verify the existing job page is visible to Git while studio jobs stay ignored.
2. Define the submission and result types in `web/lib/review.ts`. Implement the server inventory and storage in `web/lib/review-store.ts`. Enumerate only supported job content, use bounded previews and check the selected revision again before writing. One review load reads one job. One explicit submission creates one final record. Reuse the existing change stream without polling.
3. Add the action and Review tab to `web/app/jobs/[id]/page.tsx`. Build the preview, note composer and decision history in `web/components/job/Review.tsx`. Verify seeking, paragraph anchors, favorites, scene decisions and thumbnail choice before and after reload. Test duplicate submissions, changed revisions and refusal paths.
4. Document the feedback boundary and agent handoff in `SPEC.md`, `START.md` and `skills/studio-router/SKILL.md`. Keep the viewer description consistent in navigation and root documentation. Verify the state, manifest, raw inputs and other jobs remain untouched.
5. Run `npm --prefix web run typecheck`, `npm --prefix web run build`, `node tests/review.mjs`, `npm run check` and `git diff --check`. Inspect light and dark views at 1440 and 390 pixels, keyboard focus and reduced motion. Record evidence in [PROGRESS.md](../PROGRESS.md).

## Handoff

Use [the engineering queue](ROADMAP.md) for subsequent production work. Local controls and synthetic voice work stay in [FUTURE.md](../FUTURE.md).
