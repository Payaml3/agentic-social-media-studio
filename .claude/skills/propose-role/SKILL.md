---
name: propose-role
description: Use when work needs a capability no role on the team has (fundraising, business development, partnerships, design, compliance research...) - draft the role from the catalogue, propose it to the founder as one hire request with its budget and first task, and, as chief of staff, set up a role the founder approved.
---

# propose-role

**Read narrowly.** Never read a whole file over 150 lines. Use `grep -n`, then read only the line ranges you need.

Any role may propose a new specialist role; usually the product director does, during the `product-cycle`. The founder approves it once with `/approve`, and it is set up and starts with no further step from them. Everything goes through `python tools/roles.py`.

## Propose (any role)

1. Check it's needed: `python tools/roles.py list` (built-in and hired roles, open requests). Prefer an existing role when the work fits what it owns. Propose only for recurring work, not a one-off ticket.
2. Start from the closest entry in `references/catalog.md` and fit it to the venture: the mission names this venture's goal, `owns` names real files or outcomes, the first task is small and checkable.
3. Dry run, then propose:
   `python tools/roles.py propose <id> --title "..." --mission "..." --why "<the gap, with the backlog item or gate it unblocks>" --owns "..." [--owns ...] [--never "..."] [--skills "..."] --tier strongest|mid|small --access edit|research --budget <USD a month> [--cron "0 9 * * 2"] --first-title "..." --first-goal "..." --first-done-when "..." [--objective O1] --by <your role> --dry-run`
   then again without `--dry-run`. It opens one `gate:hire` request that carries the whole role; its hash is in the Scope line, so it can't change after you propose it. For a different role, propose again.
4. Budget: the smallest that does the job (a mid-tier role working a few tickets a week is usually 50 to 150 USD a month). The company budget still caps all roles together.
5. Don't wait in the run: note the request on your ticket, then carry on or release it. `/revise` comes back as a comment: propose again with the change, and close the old request with a link.

## Set up (chief of staff, on the setup ticket)

The autopilot opens a `role-setup` ticket for `role:chief-of-staff` once the founder approves.

1. On a new branch: `python tools/roles.py setup <request>`. It refuses unless the founder approved and the role is unchanged, and writes exactly that role into `founder/roles.json` and `founder/heartbeats.json`.
2. Commit only those two files. Open the pull request with the title and body it prints; keep the `Approved-in: #<request>` line. Turn on auto-merge (`gh pr merge <n> --auto --squash`).
3. The founder-gates check passes it only if it adds exactly the approved role. Once merged, the autopilot opens the role's first ticket and closes the request, and the role runs on its heartbeat like every other.
4. `tickets.py done` the setup ticket with the pull request link.

## Rules

- Never edit `founder/roles.json` or a role's budget by hand; never set up a role that isn't approved.
- A hired role keeps the standard never rules (no secrets, nothing external, no spending or legal claims without the founder, no Approved without the founder's words, no pushes to the default branch); `propose` adds them.
- Removing or changing a role, or raising its budget, is the `hire` or `budget` gate through the `gate` skill.
