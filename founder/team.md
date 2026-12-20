# Team: My Brand

The founder is CEO. Claude is the AI core and chief of staff: it plans the work, runs the weekly review and is where
every channel agent escalates. Eleven channel agents make, check and publish the videos, each on its own heartbeat
and budget.

## Org

| Seat | Who | Owns |
| --- | --- | --- |
| CEO | Founder | Goal, approvals, secrets, money, go-live |
| AI core | Claude (`chief-of-staff`) | The operating system: planning, the product backlog, briefs, memory, weekly review, views, escalations |
| Channel | `trend-scout` | Find rising, on-brand questions every 6 hours and rank outliers by how far they beat their own channel's media |
| Channel | `hook-scorer` | Turn trends into original ideas with a stated angle, reject near-duplicates, and write and score 5 hooks per i |
| Channel | `scriptwriter` | Write 2 Short scripts a day for the 3D films made on the Mac (docs/explainer-3d-brief.md; 2 Shorts a day at 1  |
| Channel | `fact-checker` | Check every claim against a source that opens, remove anything unsupported, then move the Short to stage fact_ |
| Channel | `voice` | The brand voice is the founder's cloned voice (Chatterbox), made on the Mac by the explainer3d workflow; for S |
| Channel | `visuals` | Shorts are 3D films made on the Mac and need no photos or AI stills. For long videos: free real photos first ( |
| Channel | `editor` | Shorts are rendered on the Mac by explainer3d and reach the publish inbox by themselves (film-to-inbox): never |
| Channel | `packager` | Write titles, descriptions, tags, chapters and make thumbnails that are honest and clickable. |
| Channel | `qa-policy` | Run channelkit qa and the virality predictor; send long videos to the founder for approval and pass Shorts to  |
| Channel | `publisher-analyst` | Upload what the publishing mode allows, pull analytics daily, move the cadence stage, and draft comment replie |
| Channel | `format-analyst` | Every day, check the faceless science Shorts channels that win (brands/my-brand/competitors.json and the week' |

## Epic ownership

The only copy of the epic-to-role mapping. `tools/build_team.py` and `tools/build_traceability.py` read it. List epic codes (2 to 5 capitals) after each role.

- chief-of-staff: all epics

## Schedule

| Role | Runs |
| --- | --- |
| chief-of-staff | Every session start and end; Mondays (scheduled task); every autopilot planning ticket |
| channel agents | Their heartbeat in `founder/heartbeats.json`, and whenever the autopilot hands them a ready ticket |

## Heartbeats and budgets

The only copy is `founder/heartbeats.json`: each role's heartbeat (on or off, and its schedule) and its monthly AI budget in USD. Changing it is the `budget` gate. A role on a heartbeat wakes as a cloud scheduled task, works one ticket and stops (`heartbeat` skill). `tools/heartbeat.py` logs every run's cost, warns at 80% and stops the role at 100% until next month or until the founder approves more. `python tools/heartbeat.py costs` shows this month.

## Hiring new roles

Any role can propose a specialist the team lacks (fundraising, business development, design...) with the `propose-role` skill. The proposal is one `gate:hire` approval request carrying the whole role and its budget. On your `/approve` the chief of staff sets it up through a pull request that the founder-gates check matches against the approval, and the role starts on its first task. Approved roles are listed in `founder/roles.json`.

## Rules

- One role per session.
- Roles talk only through issues, PRs, the registers and `HANDOFF.md`. They delegate with tickets (`coordinate` skill and `tools/tickets.py`): one claim per ticket, hand-offs to `role:<name>`, and every action in the activity log.
- A role proposes; the founder approves. Critical actions go through the `gate` skill and `founder/gates.json`; only the founder's own `/approve` counts, and `founder/gates.json` changes only by the founder.
