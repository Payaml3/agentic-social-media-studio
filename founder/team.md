# Team: My Brand

The founder is CEO and chairs the board. Claude is the AI core and chief of staff. The product director owns the product backlog and leads six AI roles that each own one function, and four AI advisors sit on the board. Role definitions come from the solo-to-scale plugin (`roles/`); roles hired for this venture live in `founder/roles.json`.

## Org

| Seat | Who | Owns |
| --- | --- | --- |
| CEO and chair | Founder | Goal, approvals, secrets, money, go-live |
| AI core | Claude (`chief-of-staff`) | The operating system: briefs, memory, weekly review, views |
| 00 | `product-director` | The ranked product backlog (`founder/product.json`), planning the team's work, proposing new roles |
| 01 | `research` | Evidence and business work outside software |
| 02 | `product` | Requirements, stories, screen specs; prepares decisions |
| 03 | `architect` | Stack, architecture, threat model |
| 04 | `engineer` | Product build, one story group per session |
| 05 | `qa` | Evaluation, release check, accessibility review |
| 06 | `growth` | Brand, website, docs, content, launch |
| Board | `growth-advisor` (acquisition lens), `owner-advisor` (long-term value lens), `customer-advisor` (demand lens), `risk-advisor` (regulator's lens) | Advice only; no vote |

## Epic ownership

The only copy of the epic-to-role mapping. `tools/build_team.py` and `tools/build_traceability.py` read it. List epic codes (2 to 5 capitals) after each role; `init` proposes the split and the founder confirms it.

- architect: Open (init proposes foundation, operations and audit epics)
- qa: Open (evaluation and test epics)
- growth: Open (website, docs and SDK epics)
- engineer: all other epics
- product: prepares the C-, G- and A- decisions
- research: the non-software model items

## Schedule

| Role | Runs |
| --- | --- |
| chief-of-staff | Every session start and end; Mondays (scheduled task) |
| product-director | Mondays: the product review; every autopilot planning ticket |
| research | Each discovery sprint; monthly evidence review |
| product | Each stage; whenever a decision waits |
| architect | Stage 10; quarterly review |
| engineer | Each story group |
| qa | Nightly through CI; before each release |
| growth | Weekly; each launch |
| board | Significant decisions (`board-review`); the quarterly strategy review |

## Heartbeats and budgets

The only copy is `founder/heartbeats.json`: each role's heartbeat (on or off, and its schedule) and its monthly AI budget in USD. Changing it is the `budget` gate. A role on a heartbeat wakes as a cloud scheduled task, works one ticket and stops (`heartbeat` skill). `tools/heartbeat.py` logs every run's cost, warns at 80% and stops the role at 100% until next month or until the founder approves more. `python tools/heartbeat.py costs` shows this month.

## Hiring new roles

Any role can propose a specialist the team lacks (fundraising, business development, design...) with the `propose-role` skill. The proposal is one `gate:hire` approval request carrying the whole role and its budget. On your `/approve` the chief of staff sets it up through a pull request that the founder-gates check matches against the approval, and the role starts on its first task. Approved roles are listed in `founder/roles.json`.

## Advisor routing

`board-review` asks only the advisors this table names. Each writes at most 8 lines; memos go in `board/<decision ID>.md`.

| Decision | Advisors |
| --- | --- |
| Pricing, positioning | growth, owner, customer |
| Scope, a new feature | customer, risk |
| Fundraising, large spend | owner, growth |
| Go-live, data, partners | risk, customer |
| Hiring | owner |
| Anything else hard to reverse | owner, risk |

The sales advisor (enterprise lens) is off; init asks whether to enable it at stage 20.

## Rules

- One role per session.
- Roles talk only through issues, PRs, the registers and `HANDOFF.md`. They delegate with tickets (`coordinate` skill and `tools/tickets.py`): one claim per ticket, hand-offs to `role:<name>`, and every action in the activity log.
- A role proposes; the founder approves. Critical actions go through the `gate` skill and `founder/gates.json`; only the founder's own `/approve` counts, and `founder/gates.json` changes only by the founder.
- Advisors are named by their lens, never as real people. No invented quotes, no claimed endorsement, no advisor names in anything public. The risk advisor is never legal advice.
