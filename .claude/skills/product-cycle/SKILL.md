---
name: product-cycle
description: Use for the product director's product review and planning - rank the product backlog (founder/product.json) against the goals, the board's guidance and the evidence, move items through discovery to ready, turn the top ready items into tickets for the right roles, and propose a new role when a capability is missing.
---

# product-cycle

**Read narrowly.** Never read a whole file over 150 lines. Use `grep -n`, then read only the line ranges you need.

The product director owns one ranked backlog of everything the venture could build, research or prepare next: `founder/product.json`, changed only with `python tools/product.py`. The autopilot opens a planning ticket for `role:product-director` when the review is due (every `review_every_days`, default 7) or a top ready item has no ticket; this skill works it.

## 1. Intake (read, don't rewrite)

- `python tools/goals.py show`: the North Star, objectives and key results this cycle. Every item serves one (`--objective`).
- `python tools/guidance.py show`: the board's next gate, its checks and the next actions. A gate check with no backlog item is a gap.
- `founder/playbook.md` (current stage and its gate), `HANDOFF.md`, the roadmap, and research findings in `founder/business-context.md`.
- `python tools/tickets.py log` since the last review: what shipped, what got stuck, what customers or the founder said.
- `python tools/product.py show --all`: the backlog as it stands.

## 2. Update the backlog

- New ideas: `product.py add --title ... --kind feature|research|discovery|prep|improvement|fix --problem "..." --evidence "..." --objective O1 --owner <role>`. `prep` is venture work outside the product: fundraising, partnerships, legal and compliance groundwork, hiring plans.
- Score each item honestly (RICE): reach 1 to 10, impact 0.25 / 0.5 / 1 / 2 / 3, confidence 0 to 1 (0.5 or less without evidence), effort in weeks. `product.py score <PB-n> ...`.
- Move items: idea -> discovery when it needs evidence (ticket `research` or `product`), discovery -> ready when it has evidence, a score and a clear Done when; `dropped` with a note when the evidence says no. Never `ready` on assumption alone for anything touching money, data or a regulator.
- `product.py reviewed` stamps the review.

## 3. Plan the work

For the top ready items (`product.py next`), one ticket per role and outcome:
`python tools/tickets.py new <role> --title "<outcome>" --goal "..." --done-when "..." --why "PB-n, score x" --backlog PB-n --objective O1 --parent <planning ticket> [--blocked-by <m>] --by product-director`
then `product.py move PB-n building --ticket <n>`. Typical splits: `product` specs it, `architect` for foundations, `engineer` builds, `qa` checks, `growth` tells the world, `research` finds the evidence. Order with `--blocked-by`, not prose. Don't do a role's work yourself.

## 4. Missing capability: propose a role

If an item needs a skill no role has (fundraising, business development, partnerships, design, compliance research...), don't stretch a ticket: use the `propose-role` skill, and leave the item `ready` with a note naming the proposal.

## 5. Close

Open one pull request with the backlog changes (`founder/product.json` only), `tickets.py done` the planning ticket with what you ranked, ticketed and proposed. Anything only the founder can decide (a goal, money, a go-live, a legal claim) goes through the `gate` skill.

## Rules

- The backlog is the only list of what's next. Don't keep a second one in prose.
- Shipped work is accepted against its story's criteria by `product` before the item moves to `shipped`.
- Gates are unchanged: the plan gate (if on), decision, hire, budget, deploy, external, spend, pricing, legal.
