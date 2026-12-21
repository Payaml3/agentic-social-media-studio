"""Film buffer: the Mac never waits for a script.

The Mac films one fact-checked Short at a time (explainer3d, about 3 hours each). It sat idle when every script was
still waiting for its fact check. The founder's rule (2026-12-15, raised to 9 on 2026-12-16): always keep at least 9 Shorts fact-checked, hook
81+ and not yet filmed (about 3 days at 3 a day), so the Mac can start the next one the moment it is free.

  python tools/film_buffer.py show      # what is ready for the Mac, what waits for a fact check, what is missing

How the autopilot keeps the buffer full (`tools/autopilot.py due` calls `ensure` and `priority` on every check):
1. A Short is *ready* when it is a Short at stage fact_checked or voiced, its chosen hook scores at least the brand's
   `min_hook_score_film`, and it is not filmed or published yet (the same test as `channelkit next-film`).
   It *waits for a fact check* at stage scripted with the same hook bar.
2. Below the target, `ensure` opens the missing tickets (label `film-buffer`, no parent, so no plan gate):
   one for the fact checker listing every script waiting, and one for the scriptwriter for the scripts still missing
   (target - ready - waiting). It opens none for a role that already has an open ticket.
3. Below the target, the scriptwriter and the fact checker start first, and may run past the day's run cap by up to
   `reserve_runs` runs: a busy day for the other roles never starves the fact check again. Their budgets still apply.

The weekly long video (B-05, founder 2026-12-17): when no long video is on its way (written, checked or being
filmed, and none uploaded for more than a week ahead), `ensure` also opens one scriptwriter ticket (label
`long-video`) for the next one. The Mac films it one chapter at a time between Shorts (channelkit/longform.py).

Policy: `film_buffer` in founder/heartbeats.json, optional: {"target": 3, "reserve_runs": 6}.
Python 3 standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LABEL = "film-buffer"
LONG_LABEL = "long-video"
LONG_AHEAD_DAYS = 7   # a long video uploaded for further ahead than this counts as next week's: no new one yet
ROLES = ("fact-checker", "scriptwriter")
READY_STAGES = ("fact_checked", "voiced")   # channelkit/cli.py FILM_READY
WAITING_STAGES = ("scripted",)
DEFAULTS = {"target": 9, "reserve_runs": 10}  # founder 2026-12-16: about 3 days ahead at 3 Shorts a day
HOOK_MIN = 81  # channelkit next-film's default when the brand sets none
HOOK_RE = re.compile(r"min_hook_score_film\s*:\s*(\d+)")


def settings(pol: dict[str, Any]) -> dict[str, int]:
    got = pol.get("film_buffer") if isinstance(pol.get("film_buffer"), dict) else {}
    out = {}
    for k, d in DEFAULTS.items():
        v = got.get(k, d)
        out[k] = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else d
    return out


def hook_min(root: Path, brand: str) -> int:
    try:
        m = HOOK_RE.search((root / "brands" / brand / "config.yaml").read_text(encoding="utf-8"))
    except OSError:
        return HOOK_MIN
    return int(m.group(1)) if m else HOOK_MIN


def read(p: Path) -> dict[str, Any]:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def hook_score(d: Path) -> int:
    """The chosen hook's score (channelkit/cli.py `_hook_score`)."""
    idea = read(d / "idea.json")
    chosen = idea.get("chosen_hook")
    hooks = [h for h in idea.get("hooks") or [] if isinstance(h, dict)]
    return max((int(h.get("score") or 0) for h in hooks if not chosen or h.get("hook") == chosen), default=0)


def filmed(d: Path) -> bool:
    r = d / "render"
    return (r / "short.mp4").exists() or (r / "short-youtube.mp4").exists() or (d / "publish.json").exists()


def state(root: Path) -> dict[str, Any]:
    """{"ready": [ids], "waiting": [ids], "hook_min": {brand: n}} across every brand's videos."""
    ready, waiting, bars = [], [], {}
    base = root / "videos"
    for bdir in sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
        bar = bars.setdefault(bdir.name, hook_min(root, bdir.name))
        for d in sorted(p for p in bdir.iterdir() if p.is_dir()):
            v = read(d / "video.json")
            if v.get("kind") != "short" or filmed(d) or hook_score(d) < bar:
                continue
            if v.get("stage") in READY_STAGES:
                ready.append(f"{bdir.name}/{d.name}")
            elif v.get("stage") in WAITING_STAGES:
                waiting.append(f"{bdir.name}/{d.name}")
    return {"ready": ready, "waiting": waiting, "hook_min": bars, "long": long_on_the_way(root)}


def long_on_the_way(root: Path, now: datetime | None = None) -> list[str]:
    """Long videos still being made (not rejected, not uploaded), or uploaded for more than a week ahead."""
    now = now or datetime.now(timezone.utc)
    out = []
    for vj in sorted((root / "videos").glob("*/*/video.json")):
        v = read(vj)
        if v.get("kind") != "long" or v.get("stage") == "rejected":
            continue
        pub = read(vj.parent / "publish.json")
        try:
            at = datetime.fromisoformat(pub["publish_at"]) if pub.get("publish_at") else None
        except ValueError:
            at = None
        if not pub or (at and at > now + timedelta(days=LONG_AHEAD_DAYS)):
            out.append(f"{vj.parent.parent.name}/{vj.parent.name}")
    return out


LONG_GOAL = (
    "Write next week's long video for the Mac's 3D film (B-05): one question, 8 to 12 minutes at 165 words a minute"
    " (about 1,350 to 1,950 words), in brands/<brand>/voice.md's long-form shape: a narrative with a turn,"
    " a payoff, and one real question for the comments at the end. Pick the topic from the Shorts that kept viewers"
    " best (data/<brand>/insights.md) and go deeper than the Short did. Create it with"
    " `python -m channelkit new` as kind long, renderer explainer-3d, and split its beats into 5 to 8 `chapters`"
    " in script.json, each `{\"title\": ..., \"beats\": [first, end)}`, 1 to 2 minutes each, covering every beat once"
    " in order (channelkit/longform.py checks it). Chapter titles are short and say what the viewer learns. Plan"
    " every beat for docs/explainer-3d-long-brief.md: a new framing every 4 to 6 s, an `on_screen` item every 3 to"
    " 4 s, the mascot opening each chapter after the first. Write package.json with a title of 60 characters or fewer"
    " (title case, no emoji needed), a `cover_title` of 3 to 6 words for the thumbnail, a description and tags."
    " Mark every number for the fact checker, then hand off to role:fact-checker")


def long_wanted(st: dict[str, Any], open_tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if st.get("long") or any(LONG_LABEL in labels_of(t) for t in open_tickets):
        return []
    return [{"role": "scriptwriter", "title": "Write next week's long video (8 to 12 min, chapters)",
             "goal": LONG_GOAL, "label": LONG_LABEL,
             "done_when": "One long video at stage scripted with 5 to 8 chapters that pass `python -m channelkit long"
                          " check`'s chapter rules, package.json written, handed to the fact checker"}]


def active(root: Path, pol: dict[str, Any]) -> bool:
    """Only in a repo that makes videos, with the scriptwriter's or the fact checker's heartbeat on."""
    on = any(((pol.get("roles") or {}).get(r) or {}).get("enabled") is True for r in ROLES)
    return on and (root / "videos").is_dir() and settings(pol)["target"] > 0


def low(st: dict[str, Any], cfg: dict[str, int]) -> bool:
    return len(st["ready"]) < cfg["target"]


def labels_of(t: dict[str, Any]) -> list[str]:
    return [x["name"] if isinstance(x, dict) else str(x) for x in t.get("labels") or []]


def open_for(open_tickets: list[dict[str, Any]], role: str) -> bool:
    """Any open ticket for this role covers it: a role works one ticket a run, and a second would only duplicate.
    A buffer "Write ..." ticket still open under any role also covers the scriptwriter: its scripts are in a pull
    request or with the fact checker, not on main yet (16 December: #183 rewrote the 7 topics #178 had just written)."""
    if role == "scriptwriter" and any(LABEL in labels_of(t) and str(t.get("title", "")).startswith("Write ")
                                      for t in open_tickets):
        return True
    return any(f"role:{role}" in labels_of(t) for t in open_tickets)


def wanted(st: dict[str, Any], cfg: dict[str, int], open_tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tickets to open now: (role, title, goal, done_when) for each missing one."""
    if not low(st, cfg):
        return []
    bar = max(st["hook_min"].values(), default=HOOK_MIN)
    out = []
    if st["waiting"] and not open_for(open_tickets, "fact-checker"):
        n = len(st["waiting"])
        out.append({"role": "fact-checker", "title": f"Fact-check {n} script{'s' if n != 1 else ''} so the Mac can film",
                    "goal": "Fact-check these scripts, best hook first, and move each one to stage fact_checked as soon"
                            " as it passes, one at a time, so the Mac can start filming the first while you check the"
                            " next: " + ", ".join(f"`videos/{x}`" for x in st["waiting"]),
                    "done_when": "Every script listed is at stage fact_checked, or its unsupported claim is removed or"
                                 " the script sent back to the scriptwriter with the reason"})
    missing = cfg["target"] - len(st["ready"]) - len(st["waiting"])
    if missing > 0 and not open_for(open_tickets, "scriptwriter"):
        out.append({"role": "scriptwriter", "title": f"Write {missing} 3D-film Short script{'s' if missing != 1 else ''}"
                                                     f" (hook {bar}+)",
                    "goal": f"Write {missing} new Short script{'s' if missing != 1 else ''} for the Mac's 3D films"
                            f" (docs/explainer-3d-brief.md) with a chosen hook scoring {bar} or more, at stage"
                            " scripted, then hand off to role:fact-checker. Follow the retention rules in"
                            " docs/explainer-3d-brief.md: 80-105 words, every beat 14 words or fewer (the hook too:"
                            " split it into beats; QA fails a longer beat after the film is made), `answer_beat` between 50% and 75% of the words (the payoff late, the story and mystery first),"
                            " `loop: true` with a last line that leads back into the hook."
                            " The first beat is 6 words or fewer and ends on the claim (\"Asparagus makes pee stink.\"):"
                            " the Mac's pre-render gate stops a film whose claim is spoken after 1.5 s."
                            " Plan the hook as 4 to 6 fast cuts of 0.5 to 0.9 s in the first 3 s, then 35 to 60 shots, one every 0.5 to 1.0 s (mostly new angles on scenes already built); the first frame shows a person, hand or face already doing the thing, and the first line lands by about 1 s; the mascot narrates and appears in only 2 or 3 of them."
                            " Open in the second person with a twist by 4 s (\"When you break your arm, you think the bone just grows back. It doesn't.\"), rotating the opener (If you / When you / Your ... / You've probably / You think) so it never matches the last Short's."
                            " Picture every beat the way the skill's sample film does: a dim, real place lit by the"
                            " glowing thing that explains the idea, real-looking objects at real scale, realistic"
                            " generic people (never a cartoon figure with big eyes; the mascot is the only cartoon), and for"
                            " body topics the real anatomy model, not toy organs (docs/explainer-3d-brief.md, The look"
                            " of the founder's sample film)."
                            " Give every beat an `on_screen` item built into the scene: a label with a leader line,"
                            " a running counter (days, minutes, depth), a short checklist line or a path that draws"
                            " itself, so something new appears every 1.5 to 2 s."
                            " Tell it as the story of one specific person and event (`person` in script.json: a name or"
                            " role and what happened, e.g. \"Charles Osborne, who hiccupped for 68 years\"), not a list"
                            " of facts about \"you\". Write `headline`: 2 to 6 words for the top of the frame from frame"
                            " 0, with one *key* word in colour, that asks or withholds something rather than stating the"
                            " fact (\"HE HICCUPPED FOR *68 YEARS*\", not \"HICCUPS ARE *REFLEXES*\"); give 3 or 4 beats"
                            " their own `headline` where the story turns, and name the person in the first 2 beats. Keep the mascot out of the first 6 s:"
                            " one of his 2 or 3 shots is the last one."
                            " Tell it as a small story (a person, a moment, the cause, the result), not a list of facts;"
                            " body and process topics give beats a `time_label` (\"5 MINUTES LATER\", \"DAY 7\")."
                            " Title: a short statement with one emoji, e.g. \"Why Your Stomach Growls 🤔\"."
                            " Pick topics from the brand's pillars (brands/<brand>/voice.md). Read"
                            " data/<brand>/insights.md first: follow the kept experiments, and copy what the"
                            " best Shorts had in common",
                    "done_when": f"{missing} new Short{'s' if missing != 1 else ''} at stage scripted with a chosen"
                                 f" hook of {bar}+ and every number marked for the fact checker"})
    return out


def why_line(st: dict[str, Any], cfg: dict[str, int]) -> str:
    return (f"film buffer: {len(st['ready'])} ready for the Mac, {len(st['waiting'])} waiting for a fact check"
            f" (target {cfg['target']})")


def ensure(hub: Any, root: Path, pol: dict[str, Any], open_tickets: list[dict[str, Any]]) -> list[str]:
    """Open the missing buffer tickets on GitHub; one line per action, plus the buffer's state."""
    if not active(root, pol):
        return []
    cfg = settings(pol)
    st = state(root)
    lines = [why_line(st, cfg)]
    for w in wanted(st, cfg, open_tickets) + long_wanted(st, open_tickets):
        body = "\n".join([
            f"**Role:** `role:{w['role']}`", "**Opened by:** the autopilot (`tools/film_buffer.py`)",
            "**Parent:** none", "**Blocked by:** nothing", "", "## Goal", f"> {w['goal']}", "",
            "## Done when", f"> {w['done_when']}", "", "## Why",
            (f"> The founder's rule: always keep at least {cfg['target']} Shorts fact-checked and ready, so the Mac"
             " never waits. " + why_line(st, cfg) + "." if w.get("label") != LONG_LABEL else
             "> The founder's rule (B-05): one long video a week, published Fridays 15:00 UTC. No long video is on"
             " its way now."), "",
            f"Claim it with `python tools/tickets.py claim <n> --role {w['role']}` before starting."])
        made = hub.api("issues", "-X", "POST", payload={"title": w["title"], "body": body,
                                                        "labels": ["ticket", f"role:{w['role']}", w.get("label", LABEL)]})
        hub.record(made["number"], w["role"], "opened",
                   "no long video on its way" if w.get("label") == LONG_LABEL else "film buffer below target", to=w["role"])
        lines.append(f"film buffer: opened #{made['number']} for role:{w['role']}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Keep Shorts fact-checked and ready for the Mac")
    ap.add_argument("cmd", choices=["show"])
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    pol = read(a.root / "founder" / "heartbeats.json")
    cfg, st = settings(pol), state(a.root)
    print(why_line(st, cfg))
    for k in ("ready", "waiting"):
        for x in st[k]:
            print(f"  {k}: {x}")
    missing = cfg["target"] - len(st["ready"]) - len(st["waiting"])
    if missing > 0:
        print(f"  scripts to write: {missing}")
    print(f"  long video on its way: {', '.join(st['long']) or 'none (a scriptwriter ticket is due)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
