---
name: heartbeat
description: Use when a scheduled task wakes a role, or to set up or review role heartbeats and AI budgets - check the role's budget, take its run lock, resume or claim one ticket, work it, hand off or open a pull request or approval request, record the run's cost, and stop; also lists schedules, task prompts and spend per role.
---

# heartbeat

**Read narrowly.** Never read a whole file over 150 lines. Use `grep -n`, then read only the line ranges you need.

A heartbeat is one short, unattended run of one role: one ticket, within its budget, then stop. The policy is `founder/heartbeats.json` (founder-owned; changing it is the `budget` gate). Everything goes through `python tools/heartbeat.py`.

## Set up (chief-of-staff, with the founder)

1. The founder sets `enabled` and `monthly_budget_usd` per role in `founder/heartbeats.json`, through a pull request with the `founder-approved` label. A role without a budget never runs.
2. `python tools/heartbeat.py plan` prints each role's schedule (cron, UTC), budget, spend, and the prompt for its task.
3. The founder creates one cloud scheduled task per enabled role on this repo, with that schedule, that prompt, and the role's model from the `AGENTS.md` table (Claude Code: `/schedule`, or the scheduled tasks page). Creating them is the founder's step: tasks spend money.

## Each run

1. `python tools/heartbeat.py start <role>`.
   - Exit 6 (stop): heartbeat off, paused, no budget, the role's or the company's budget spent, or another run of this role is active. Do nothing else; end the turn. At 100% it opens one budget request for the founder.
   - Exit 2 (nothing to do): no ready ticket. Run step 5 and stop. No other work.
   - Exit 5: GitHub was unclear; nothing is claimed. Stop.
   - Exit 0: it prints `resume #n` (your earlier claim) or `work on #n` (claimed now, atomically). It also prints the budget left; over 80%, keep the run small.
   - It also prints the role's rubric: 3 to 6 yes/no checks the run is graded on (defaults in `tools/heartbeat.py`; a `rubric` list on the role in `founder/heartbeats.json` replaces them).
2. Read the ticket's Goal and Done when, and its goal chain. Work only on it, as that role, inside this run.
3. Gated actions (deploy, external, spend, pricing...) go through the `gate` skill: request approval and do not wait in the run. Release or block the ticket and end.
4. Finish with one of (the `coordinate` skill):
   - open a pull request that closes the ticket (`Closes #n`); then `tickets.py handoff` to `qa` or the reviewer role, or `done` if nothing is left;
   - `tickets.py handoff <n> --to <role> --note "<state, what's left, where>"`;
   - `tickets.py block` or `release` with the state, when it can't go on.
   A ticket you keep claimed is resumed next run; say so in its comment.
5. `python tools/heartbeat.py end <role> --ticket <n> --outcome <worked|no-work|blocked|approval|failed> --session <https link> --model <tier> --note "<one line>"`: it records the run (cost measured from this session's transcript, or `--usd`, else a flat estimate; its time, ticket and objective) and frees the run lock. `worked` means a PR, handoff or done; `approval` means you asked for one. For a run that worked on a ticket, add `--checks <passed>/<total>`: grade your own output against each rubric check honestly, and say which failed in the note. A check you can't verify counts as failed. Always run it, even after exit 2 (`no-work`) or an error (`failed`).

## When a step keeps failing

After two failures on the same step, drop one rung and say so in the ticket comment: (1) re-read the docs or the spec and retry once; (2) the plain manual route (the GitHub UI step, the simpler command); (3) the closest known-good example in the repo; (4) stop: `tickets.py block` with what failed and what you tried. Never loop on a step: the run's budget is the founder's money.

## Before changing a role's model

Re-run its evals first (`evals/README.md`): each case is a past ticket with a known-good result. Record each with `end <role> --eval <case> --checks <p>/<t> --model <new>`. Change the model only if it passes as many cases as the current one. Eval runs never merge and stay out of the pass rate.

## Autopilot (agents start themselves)

- On when `founder/heartbeats.json` has `"autopilot": {"enabled": true}` and the repo has the `CLAUDE_CODE_OAUTH_TOKEN` (or `ANTHROPIC_API_KEY`) secret. The `agents` workflow then runs `python tools/autopilot.py due` on every ticket event and every three hours, and starts this skill for each role with work ready; a handoff starts the next role within minutes. Without the secret, cloud scheduled tasks still work as above.
- Planning: when the playbook's current stage, a live initiative, the product review or a top ready backlog item has no open ticket (`stage:<n>`, `initiative:<id>`, `product-review`, `pb:<PB-n>` labels), the product director (the chief of staff while its heartbeat is off) gets one ticket labelled `autopilot-plan` listing the gaps. Work it with `product-cycle` and `coordinate`: label existing tickets that already cover a gap, open one ticket per role for the rest (`--stage` or `--initiative`, ordered with `--blocked-by`, the plan ticket as `--parent`), then `done`. `autopilot.py gaps` shows them.
- Hiring: each check also sets up roles the founder approved (`propose-role`): a setup ticket for the chief of staff, then the new role's first ticket once it is merged.
- Limits stay: heartbeat on, budget left, not paused, one run per role, `max_runs_per_day`. Founder gates are unchanged.
- What waits on the founder (approvals, escalations, blocked work) goes to the `needs-you` issue and the dashboard, and the founder gets an email (`tools/notify.py`).

## Budgets

- Costs are AI usage only (API-equivalent prices in the policy), one issue per month labelled `cost-log`. `python tools/heartbeat.py costs` shows spend per role against budget and the month-end forecast; `runs` lists the run log with the success rate.
- 80%: a warning in the cost log (and on the ticket). 100%: `start` refuses until next month, or until the founder `/approve`s the budget request, which adds one more month's budget for this month. The same holds for `company.monthly_budget_usd`, all roles together: at 100% every role stops.
- Interactive sessions count too: the `handoff` skill runs `heartbeat.py end <role>` with the session's cost.
- Never edit `founder/heartbeats.json`, a cost entry or a budget request yourself. A budget raise is the founder's.

## Rules

- One ticket per run, one run per role at a time. Never claim a second ticket in the same run.
- No questions to the founder inside a run: nobody is watching. Put them on the ticket or an approval request.
- Write `role:<name>`, never `@<name>`.
