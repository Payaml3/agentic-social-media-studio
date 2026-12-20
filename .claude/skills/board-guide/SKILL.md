---
name: board-guide
description: Turn the advisory board's advice into standing guidance the founder can steer by - readiness ladders, phases and gates, assumptions with their levers, the next actions and each lens's watch metric - and refresh it when the status changes. Runs from a board brief, inside the weekly review, and when a phase ends.
---

# board-guide

**Read narrowly.** Never read a whole file over 150 lines. Use `grep -n`, then read only the line ranges you need. Use `git diff` and `git log` to see changes.

Model: mid-tier for a refresh; strongest for a first write from a new brief. The output is `founder/board/guidance.json` (format: `references/guidance-format.md`), shown on the dashboard's Board guidance tab and Overview card.

## When

- **New brief:** the founder shares the board's advice (a board brief, a consultant's note the board reviewed). Save it unchanged as `founder/board/<date>-<topic>.md`, then write the guidance from it.
- **Refresh:** every weekly review (step "Then", before the PR), and whenever a phase's gate is met or its end date passes.

## 1. Read the evidence

`python3 tools/guidance.py show` (the guidance with each gate's state), the top of `founder/status.md` (where the build is, open founder items), `python3 tools/goals.py show`, and the pipelines if the repo has them (`founder/pipelines.json`, the `pipeline:*` issues). Note what changed since `updated`.

## 2. Refresh, through the four lenses

For each lens in `founder/team.md` ("## Advisor routing"), adopt its charter from `roles/<lens>-advisor.yaml` and ask its question against the evidence. Then update only what the evidence moves:
- **Ladders:** move `current` only with evidence that meets the level's proof (name it in `proof`). Never claim a level early; the honest level is the lower one.
- **Phases:** a gate whose checks are met becomes `done` and the next one `current`. Past its end date and not met: keep it current and set the `no` path in the summary.
- **Assumptions:** fill `actual` once a real number exists (with its source). Past the `adjust_if` line: status `adjust`, so it reaches Needs you. After the founder pulls the lever: `adjusted`, `kept` or `dropped`.
- **Actions:** tick what is done (with evidence), add at most 3 new ones, keep them in order. Each one feeds a gate check.
- **Lenses:** update `today`, and the `value` of any watch metric that is not read live.

Set `updated` to today and rewrite `summary` in 2 to 4 sentences: where the company is, the gate ahead, the one thing to do next.

## 3. Check and hand over

1. `python3 tools/guidance.py check` must pass.
2. On a new brief, or when a ladder level, a phase or a lever changes: a PR (`board/<date>`) that the founder merges. Merging is approval; until then it is Proposed advice. In the weekly review, the change rides in the review's own PR.
3. A gate at risk or an assumption to adjust shows in Needs you by itself; say it in the PR's first line too.

## Rules

- The board names advisors by lens only. It is Claude in those roles, never real people, and never legal or financial advice. Say so wherever the guidance is shown outside the dashboard.
- Numbers in guidance are estimates until a source backs them; keep plan and actual apart.
- Never change `founder/goals.json`, `status.md` or `decisions.md` from this skill. Propose a goal change in the PR text; a decision goes through `board-review` and `record-decision`.
- No personal contact details in the guidance or the brief.
