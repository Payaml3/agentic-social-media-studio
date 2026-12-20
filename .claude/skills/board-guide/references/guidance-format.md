# founder/board/guidance.json

One object. Every list is optional; `python3 tools/guidance.py check` validates it.

```json
{
  "updated": "2026-11-30",
  "headline": "Pre-seed proves the business. Seed scales it.",
  "summary": "Two to four sentences: where we are, the gate ahead, the one next thing.",
  "source": "founder/board/2026-11-30-next-stages.md",
  "ladders": [
    {"id": "TRL", "name": "Technology readiness", "current": 4, "next": 5,
     "claim_next_when": "the core runs on public testnets with a live model",
     "levels": [{"level": 4, "name": "Validated in the lab", "proof": "synthetic data, local chain", "when": "Done"}]}
  ],
  "phases": [
    {"id": "checkpoint", "name": "Checkpoint", "from": "2026-12", "to": "2027-02-06", "status": "current",
     "gate": "2+ design partners or LOIs, or a CTO", "rule": "any",
     "checks": [{"text": "Design partners or LOIs", "metric": "pipeline:design-partners", "target": 2}],
     "yes": "all in", "no": "switch to the job search", "work": "What the phase does."}
  ],
  "assumptions": [
    {"name": "Exception rate", "plan": "set in shadow month 1", "actual": "", "adjust_if": "over 5% go to a person",
     "lever": "tune default rules", "status": "estimate", "review": "shadow"}
  ],
  "actions": [
    {"text": "Book 10 discovery calls", "phase": "checkpoint", "status": "todo", "feeds": "LOIs",
     "metric": "kr:O1.1", "target": 10, "link": "#goals"}
  ],
  "lenses": [
    {"lens": "growth", "question": "Which channel brings the first design partners?", "today": "own network",
     "watch": "discovery calls booked per week", "metric": "kr:O1.1", "value": 0}
  ]
}
```

- **status:** phase `done`, `current`, `next`, `later` (one current at most); assumption `estimate`, `on track`, `adjust`, `kept`, `adjusted`, `dropped`; action `todo`, `doing`, `done`, `dropped`.
- **rule:** `all` (default) or `any` of the gate checks.
- **metric:** `pipeline:<id>` (a pipeline's value), `pipeline:<id>@<stage>` (cards at that stage or later), `kr:<O1.1>`, `north-star`, `finance:runway_months`. Without one, `value` is shown as written. Pipelines and runway update live on the dashboard; key results at each build.
- **dates:** `YYYY-MM` (the end of that month) or `YYYY-MM-DD`.
- A current phase within 21 days of its end (or past it) with its gate not met, and any assumption at `adjust`, go to Needs you.
