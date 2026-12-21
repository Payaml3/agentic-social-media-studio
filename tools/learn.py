"""Learning loop: every change to how we make Shorts is an experiment, measured on YouTube and kept or undone.

The founder (2026-12-15): the system should keep improving itself from the numbers, and check every change's
effect after it ships. The loop:

1. `data/<brand>/experiments.json` lists each change: what changed, the date its scripts start (`from`), the
   metric it should move and which way. The analyst adds the next one; the first ones are seeded below.
2. `analytics.yml` pulls per-video YouTube Analytics daily into `data/<brand>/channel.json`.
3. `python tools/learn.py report` joins those numbers to our videos (publish.json's youtube_id), leaves out videos
   younger than `settle_days`, and compares each experiment's videos with the ones just before it: median of the
   metric, lift, and a verdict once both sides have `min_videos`. It writes `data/<brand>/insights.md` and
   `insights.json`, and the best and worst Shorts so far with what they had in common.
4. `tools/autopilot.py due` calls `ensure`: when an experiment has a fresh verdict, or the last review is a week
   old, it opens one ticket (label `learn`) for role:publisher-analyst: record the verdict (keep or undo the
   change), then propose at most one new experiment and hand the script change to role:scriptwriter.
5. The scriptwriter's tickets point at `insights.md`, so what worked becomes the next scripts' rule.

  python tools/learn.py report [--brand my-brand]   # write insights.md/json and print the summary
Python 3 standard library only.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LABEL = "learn"
ROLE = "publisher-analyst"
BRAND = "my-brand"
SETTLE_DAYS = 2        # Shorts get most of their first views in two days
MIN_VIDEOS = 3         # on each side before a verdict
CLEAR_LIFT = 0.10      # a 10% move in the median is a result; less is "no clear effect"
MAX_TRIALS = 2          # the founder 2026-12-18: at most 2 changes on trial at once (same-day starts count as one)
MIN_TRIAL_DAYS = 7      # a new trial starts at least a week after the last one: about 14 Shorts, enough for a verdict
REVIEW_EVERY_DAYS = 1   # founder 2026-12-16: a daily improvement report, changes applied automatically
# YouTube Partner Program for channels applying from 2027-02-01 (Tubefilter, 2026-08-10; check support.google.com
# /youtube/answer/72851): 1,000 subscribers and either 8,000 public watch hours in 365 days or 20M Shorts views in 90.
YPP = {"subscribers": 1000, "watch_hours": 8000, "shorts_views_90d": 20_000_000}
GOOD_PCT_WATCHED = 70   # a Short most viewers watch to the end; under it, retention is the first lever
GOOD_SUBS_PER_1K = 2.0
# Founder 2026-12-17: "we must get stayed to watch above 80". Studio's "Stayed to watch" is about engagedViews / views
# (the plays that went past the first seconds). Our first Shorts sat at 15 to 58%.
STAYED_TARGET = 80
STAYED_NEXT_STEP = 70   # the founder 2026-12-20: 60%+ on every Short now, then 70% (the floor of the viral range)
# the founder 2026-12-20: retention is the channel's main goal, and the whole system (scripts, films, the analyst and the
# competitor watch) works to move these numbers. Bands from the breakout-Shorts studies (no official YouTube figure):
# stayed to watch under 60% rarely takes off, 70 to 90% is where breakouts sit; average % viewed 50-60% is decent,
# 70%+ strong, over 100% means rewatches (the loop ending).
RETENTION_GOAL = {"stayed_pct": {"now": 60, "next": STAYED_NEXT_STEP, "viral": "70 to 90%"},
                  "averageViewPercentage": {"now": 60, "next": GOOD_PCT_WATCHED, "viral": "70 to 100%+"}}

# Metrics the analyst can name. Ratios per 1,000 views come from the raw counts.
METRICS = {
    "averageViewPercentage": "average % of the Short watched (over 100 means rewatches)",
    "averageViewDuration": "average seconds watched",
    "stayed_pct": "% of viewers who stayed to watch instead of swiping away (engagedViews / views)",
    "views": "views",
    "subs_per_1k": "new subscribers per 1,000 views",
    "shares_per_1k": "shares per 1,000 views",
    "likes_per_1k": "likes per 1,000 views",
    "comments_per_1k": "comments per 1,000 views",
}

SEED = {
    "about": "Each change to how we make Shorts, measured on YouTube (tools/learn.py). The analyst adds one at a"
             " time; the verdict decides whether the change stays.",
    "reviewed": "",
    "experiments": [
        {"id": "retention-rules", "change": "About 35 s, answer within 12 s, loop ending, hook at 0:00 on the moving"
                                            " film with a see-through title band (founder 2026-12-15)",
         "from": "2026-12-16", "metric": "averageViewPercentage", "goal": "up", "status": "running"},
        {"id": "fun-topics", "change": "Funnier, slightly gross everyday-body topics first (founder 2026-12-15)",
         "from": "2026-12-16", "metric": "views", "goal": "up", "status": "running"},
    ],
}


def read(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def experiments_path(root: Path, brand: str) -> Path:
    return root / "data" / brand / "experiments.json"


def load_experiments(root: Path, brand: str) -> dict[str, Any]:
    got = read(experiments_path(root, brand))
    return got if isinstance(got, dict) and isinstance(got.get("experiments"), list) else json.loads(json.dumps(SEED))


def _num(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def derive(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    views = _num(row.get("views"))
    for k, src in (("subs_per_1k", "subscribersGained"), ("shares_per_1k", "shares"),
                   ("likes_per_1k", "likes"), ("comments_per_1k", "comments")):
        out[k] = round(_num(row.get(src)) / views * 1000, 2) if views and src in row else None
    out["stayed_pct"] = round(min(_num(row["engagedViews"]) / views, 1) * 100, 1) \
        if views and row.get("engagedViews") is not None else None
    return out


def videos(root: Path, brand: str, today: date, settle_days: int = SETTLE_DAYS) -> list[dict[str, Any]]:
    """Our published Shorts with their numbers: id, title, created, published, hook, metrics. Unsettled left out."""
    rows = {r.get("video"): derive(r) for r in (read(root / "data" / brand / "channel.json", {}) or {})
            .get("per_video", []) if isinstance(r, dict) and r.get("video")}
    out = []
    base = root / "videos" / brand
    for d in sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
        pub, v = read(d / "publish.json", {}) or {}, read(d / "video.json", {}) or {}
        yid = pub.get("youtube_id")
        if not yid or yid not in rows:
            continue
        stamp = str(pub.get("publish_at") or pub.get("uploaded_at") or "")
        when = stamp[:10]
        try:
            if (today - date.fromisoformat(when)).days < settle_days:
                continue
        except ValueError:
            continue
        idea = read(d / "idea.json", {}) or {}
        hooks = [h for h in idea.get("hooks") or [] if isinstance(h, dict)]
        chosen = idea.get("chosen_hook")
        hook = max((int(_num(h.get("score"))) for h in hooks if not chosen or h.get("hook") == chosen), default=0)
        out.append({"id": d.name, "title": v.get("title", d.name), "kind": v.get("kind", ""),
                    "created": str(v.get("created", ""))[:10], "published": when, "slot": stamp[11:16], "youtube_id": yid,
                    "hook": hook, "metrics": rows[yid]})
    return out


def _median(vals: list[float]) -> float | None:
    return round(statistics.median(vals), 2) if vals else None


def compare(exp: dict[str, Any], vids: list[dict[str, Any]], all_from: list[str],
            min_videos: int = MIN_VIDEOS) -> dict[str, Any]:
    """This experiment's videos (created on or after `from`, before the next experiment with a later start)
    against the same number of videos just before `from`."""
    metric, start = exp.get("metric", ""), str(exp.get("from", ""))
    later = sorted(f for f in all_from if f > start)
    end = later[0] if later else "9999"
    have = [v for v in vids if v["metrics"].get(metric) is not None]
    after = [v for v in have if start <= v["created"] < end]
    before = sorted((v for v in have if v["created"] < start), key=lambda v: v["created"])[-max(len(after), min_videos):]
    a = _median([_num(v["metrics"][metric]) for v in after])
    b = _median([_num(v["metrics"][metric]) for v in before])
    res: dict[str, Any] = {"id": exp.get("id"), "metric": metric, "before_n": len(before), "after_n": len(after),
                           "before": b, "after": a, "lift": None, "verdict": "waiting for videos"}
    if a is not None and b:
        res["lift"] = round(a / b - 1, 3)
    if len(after) >= min_videos and len(before) >= min_videos and res["lift"] is not None:
        good = res["lift"] if exp.get("goal", "up") == "up" else -res["lift"]
        res["verdict"] = "worked" if good >= CLEAR_LIFT else "hurt" if good <= -CLEAR_LIFT else "no clear effect"
    return res


def leaders(vids: list[dict[str, Any]], metric: str = "averageViewPercentage", n: int = 3) -> dict[str, list]:
    have = sorted((v for v in vids if v["metrics"].get(metric) is not None), key=lambda v: _num(v["metrics"][metric]))
    pick = lambda xs: [{"id": v["id"], "title": v["title"], metric: v["metrics"][metric],  # noqa: E731
                        "views": v["metrics"].get("views"), "hook": v["hook"]} for v in xs]
    return {"best": pick(list(reversed(have[-n:]))), "worst": pick(have[:n])}


def by_slot(vids: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each publishing slot (UTC, brands/<brand>/config.yaml slots_utc): how many Shorts, median views and % watched.
    The analyst proposes moving a slot only when one is clearly behind with enough Shorts on each side."""
    slots: dict[str, list[dict[str, Any]]] = {}
    for v in vids:
        if v.get("slot"):
            slots.setdefault(v["slot"], []).append(v)
    return [{"slot": k, "n": len(xs), "views": _median([_num(v["metrics"].get("views")) for v in xs]),
             "averageViewPercentage": _median([_num(v["metrics"].get("averageViewPercentage")) for v in xs])}
            for k, xs in sorted(slots.items())]


def can_start(ex: dict[str, Any], today: date) -> tuple[bool, str]:
    """May a new experiment start tomorrow? Fewer than MAX_TRIALS running, and the newest at least MIN_TRIAL_DAYS old."""
    trials = sorted({str(e.get("from", "")) for e in ex.get("experiments", []) if e.get("status") == "running"})
    if len(trials) >= MAX_TRIALS:
        return False, f"{len(trials)} trials running (from {', '.join(trials)}); at most {MAX_TRIALS}"
    if trials:
        try:
            age = (today - date.fromisoformat(trials[-1])).days
        except ValueError:
            age = MIN_TRIAL_DAYS
        if age < MIN_TRIAL_DAYS:
            return False, f"the newest trial started {age} days ago; wait {MIN_TRIAL_DAYS} so it gets enough Shorts"
    return True, "a new experiment may start tomorrow"


def social(root: Path, brand: str) -> list[dict[str, Any]]:
    """Facebook and Instagram Reels numbers per Short (channel.json `social`, channelkit/social_insights.py)."""
    s = (read(root / "data" / brand / "channel.json", {}) or {}).get("social") or {}
    return [r for r in s.get("per_video", []) if isinstance(r, dict)]


def monetization(root: Path, brand: str, vids: list[dict[str, Any]]) -> dict[str, Any]:
    """Where the channel stands against the Partner Program, and the levers in order: what to change next."""
    ch = read(root / "data" / brand / "channel.json", {}) or {}
    subs, hours = ch.get("subscribers"), ch.get("watch_hours_365d")
    views = sum(_num(r.get("views")) for r in ch.get("per_video", []) if isinstance(r, dict))
    pct = _median([_num(v["metrics"].get("averageViewPercentage")) for v in vids
                   if v["metrics"].get("averageViewPercentage") is not None])
    s1k = _median([_num(v["metrics"].get("subs_per_1k")) for v in vids if v["metrics"].get("subs_per_1k") is not None])
    levers = []
    stay = _median([_num(v["metrics"].get("stayed_pct")) for v in vids if v["metrics"].get("stayed_pct") is not None])
    if stay is not None and stay < RETENTION_GOAL["stayed_pct"]["next"]:
        levers.append(f"Stayed to watch first: median {stay}% (aim {RETENTION_GOAL['stayed_pct']['now']}%+ now, then"
                      f" {RETENTION_GOAL['stayed_pct']['next']}%). The first frame and the first line decide it: a"
                      " person or a body part the viewer owns, a line about something they have felt, not the answer.")
    if pct is not None and pct < GOOD_PCT_WATCHED:
        levers.append(f"Retention first: median {pct}% watched (aim {GOOD_PCT_WATCHED}%+). Sharper first second,"
                      " the payoff held until 50 to 75% of the words, shorter beats, a loop ending.")
    if s1k is not None and s1k < GOOD_SUBS_PER_1K:
        levers.append(f"Subscribers: {s1k} per 1,000 views (aim {GOOD_SUBS_PER_1K}+). A reason to follow: a"
                      " series name and a spoken 'follow for the next weird question' on the end card.")
    if views and pct is not None and pct >= GOOD_PCT_WATCHED:
        levers.append("Reach: retention is good; post both slots every day and test bigger, weirder topics.")
    if not levers:
        levers.append("Not enough settled numbers yet: keep 2 Shorts a day and let the running experiments finish.")
    return {"subscribers": subs, "subscribers_target": YPP["subscribers"], "watch_hours_365d": hours,
            "watch_hours_target": YPP["watch_hours"], "views_365d": int(views),
            "shorts_views_target_90d": YPP["shorts_views_90d"], "median_pct_watched": pct, "subs_per_1k": s1k,
            "levers": levers}


def retention_goal(vids: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The channel's main goal (the founder 2026-12-20): each retention number's median, its targets, and how many of the
    last 10 Shorts reach the current target, so every report says whether the system is moving them."""
    recent = sorted(vids, key=lambda v: str(v.get("published", "")))[-10:]
    out = []
    for key, goal in RETENTION_GOAL.items():
        vals = [_num(v["metrics"][key]) for v in recent if v["metrics"].get(key) is not None]
        out.append({"metric": key, "label": METRICS[key], "median_last_10": _median(vals), "n": len(vals),
                    "at_now": sum(x >= goal["now"] for x in vals), **goal})
    loops = [_num(v["metrics"]["averageViewPercentage"]) for v in recent
             if v["metrics"].get("averageViewPercentage") is not None]
    out.append({"metric": "rewatch", "label": "Shorts watched over 100% on average (people loop it)",
                "n": len(loops), "at_now": sum(x > 100 for x in loops)})
    return out


def retention_now(vids: list[dict[str, Any]]) -> dict[str, Any]:
    """The retention numbers as flat values, for the key results' `live` source in founder/goals.json (O1.1 to O1.3),
    so the dashboard's goals move with every analytics run."""
    g = {x["metric"]: x for x in retention_goal(vids)}
    return {"stayed_pct_median_last_10": g["stayed_pct"]["median_last_10"],
            "avg_viewed_median_last_10": g["averageViewPercentage"]["median_last_10"],
            "shorts_at_60_stayed_last_10": g["stayed_pct"]["at_now"]}


def stayed(vids: list[dict[str, Any]], target: float = STAYED_TARGET) -> dict[str, Any]:
    """Every Short's stayed-to-watch % against the target, worst first, and how many reach it."""
    rows = sorted(({"title": v["title"], "stayed_pct": v["metrics"]["stayed_pct"], "views": v["metrics"].get("views")}
                   for v in vids if v["metrics"].get("stayed_pct") is not None), key=lambda r: r["stayed_pct"])
    return {"target": target, "next_step": STAYED_NEXT_STEP,
            "at_next_step": sum(r["stayed_pct"] >= STAYED_NEXT_STEP for r in rows), "median": _median([r["stayed_pct"] for r in rows]),
            "at_target": sum(r["stayed_pct"] >= target for r in rows), "shorts": rows}


def _beat_at(root: Path, brand: str, vid_dir: str, ratio: float) -> str:
    """The script line playing at this share of the video, by word count (the narration runs the whole Short)."""
    script = read(root / "videos" / brand / vid_dir / "script.json", {}) or {}
    beats = [str(b.get("text", "")) for b in script.get("beats", []) if isinstance(b, dict)]
    words = [max(len(b.split()), 1) for b in beats]
    total, seen = sum(words), 0
    for b, w in zip(beats, words):
        seen += w
        if total and seen / total >= ratio:
            return b
    return beats[-1] if beats else ""


def dropoffs(root: Path, brand: str, vids: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Where viewers leave each Short: the retention curve at the start, the middle and the end, and the point
    after the first 5% where it falls hardest, with the line of the script playing there. The swipe-away at the
    very start is the stayed-to-watch number; this is the next lever, line by line (founder 2026-12-18)."""
    curves = (read(root / "data" / brand / "channel.json", {}) or {}).get("retention") or {}
    out = []
    for v in vids:
        c = sorted((p for p in curves.get(v["youtube_id"], []) if isinstance(p, list) and len(p) == 2), key=lambda p: p[0])
        if len(c) < 5:
            continue
        at = lambda r: min(c, key=lambda p: abs(p[0] - r))[1]
        drops = [(c[i - 1][1] - c[i][1], c[i][0]) for i in range(1, len(c)) if c[i][0] >= 0.05]
        size, where = max(drops) if drops else (0.0, 0.0)
        out.append({"title": v["title"], "start": round(c[0][1] * 100), "middle": round(at(0.5) * 100),
                    "end": round(at(1.0) * 100), "drop_at": round(where * 100), "drop": round(size * 100, 1),
                    "line": _beat_at(root, brand, v["id"], where)})
    return sorted(out, key=lambda r: -r["drop"])


TARGET_AGES = ("age18-24",)   # voice.md: aim at 16 to 24 (13 to 17 is reached too, never aimed at)
FEED_HEAVY = 80               # % of Shorts views from the Shorts feed above which post time matters little
SMALL_SAMPLE_VIEWS = 3000     # a video's age split under this many views is a handful of signed-in viewers


def _shares(rows: list[dict[str, Any]], key: str, metric: str = "views", n: int = 10) -> list[dict[str, Any]]:
    total = sum(_num(r.get(metric)) for r in rows)
    out = [{"name": str(r.get(key)), "pct": round(_num(r.get(metric)) / total * 100, 1)} for r in rows if total]
    return sorted(out, key=lambda x: -x["pct"])[:n]


def _ages(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(({"name": str(r.get("ageGroup")), "pct": round(_num(r.get("viewerPercentage")), 1)} for r in rows),
                  key=lambda x: x["name"])


def audience(root: Path, brand: str) -> dict[str, Any]:
    """Who is watching, from channel.json's `audience` (Studio's Audience and Content tabs, last 28 days), and the
    levers it points at. The founder 2026-12-19: the analytics agent uses the full Studio data, not screenshots."""
    ch = read(root / "data" / brand / "channel.json", {}) or {}
    a = ch.get("audience") or {}
    if not a or not any(a.get(k) for k in ("countries", "ages", "traffic", "daily")):
        return {}
    titles = {}
    for d in (root / "videos" / brand).glob("*/publish.json"):
        pub, v = read(d, {}) or {}, read(d.parent / "video.json", {}) or {}
        if pub.get("youtube_id"):
            titles[pub["youtube_id"]] = v.get("title", d.parent.name)
    views = {r.get("video"): _num(r.get("views")) for r in ch.get("per_video", []) if isinstance(r, dict)}
    daily = [r for r in a.get("daily", []) if r.get("day")]
    last7 = sum(_num(r.get("views")) for r in daily[-7:])
    prev7 = sum(_num(r.get("views")) for r in daily[-14:-7])
    out: dict[str, Any] = {
        "window": f"{a.get('start')} to {a.get('end')}",
        "countries": _shares(a.get("countries", []), "country"),
        "ages": _ages(a.get("ages", [])),
        "gender": [{"name": str(r.get("gender")), "pct": round(_num(r.get("viewerPercentage")), 1)} for r in a.get("gender", [])],
        "devices": _shares(a.get("devices", []), "deviceType", "estimatedMinutesWatched"),
        "traffic": _shares(a.get("traffic", []), "insightTrafficSourceType"),
        "subscribed": _shares(a.get("subscribed", []), "subscribedStatus"),
        "views_last_7d": int(last7), "views_prev_7d": int(prev7),
        "trend_pct": round((last7 - prev7) / prev7 * 100) if prev7 else None,
        "subs_net_28d": int(sum(_num(r.get("subscribersGained")) - _num(r.get("subscribersLost")) for r in daily)),
        "videos": [],
        "errors": a.get("errors") or {},
    }
    for vid, one in (a.get("videos") or {}).items():
        top = (one.get("countries") or [{}])[0]
        ages = _ages(one.get("ages") or [])
        out["videos"].append({"video": vid, "title": titles.get(vid, vid), "views": int(views.get(vid, 0)),
                              "top_country": top.get("country"), "top_country_pct":
                                  round(_num(top.get("views")) / views[vid] * 100, 1) if views.get(vid) else None,
                              "ages": ages, "age_sample_small": views.get(vid, 0) < SMALL_SAMPLE_VIEWS or len(ages) < 3})
    out["levers"] = audience_levers(out)
    return out


def audience_levers(a: dict[str, Any]) -> list[str]:
    """Plain rules from who is watching; the analyst acts on them (voice.md picks, slots.json, the brief)."""
    out = []
    feed = next((t["pct"] for t in a.get("traffic", []) if t["name"] == "SHORTS"), None)
    if feed is not None and feed >= FEED_HEAVY:
        out.append(f"{feed}% of views come from the Shorts feed, which spreads a Short over days: post time is a small"
                   " lever. Judge slot tests on stayed_pct and only move a slot after a clear verdict.")
    target = sum(x["pct"] for x in a.get("ages", []) if x["name"] in TARGET_AGES)
    top_age = max(a.get("ages", []), key=lambda x: x["pct"], default=None)
    if top_age and target and top_age["name"] not in TARGET_AGES:
        out.append(f"Ages 18 to 24 are {round(target, 1)}% of viewers and {top_age['name'][3:]} is the biggest group"
                   f" ({top_age['pct']}%). Keep topics everyone shares (the body pillar) and the voice for 16 to 24;"
                   " don't chase older viewers.")
    if a.get("countries") and a["countries"][0]["pct"] < 25:
        out.append(f"No single home country (top: {a['countries'][0]['name']} {a['countries'][0]['pct']}%): keep"
                   " references, units and slang understood everywhere English is spoken.")
    sub = next((t["pct"] for t in a.get("subscribed", []) if t["name"] == "SUBSCRIBED"), None)
    if sub is not None and sub < 5:
        out.append(f"Only {sub}% of views come from subscribers: every Short needs its series name and the"
                   " 'Follow for the next one' line (voice.md, Series).")
    tv = sum(d["pct"] for d in a.get("devices", []) if d["name"] in ("TV", "TABLET"))
    if tv >= 20:
        out.append(f"{round(tv, 1)}% of watch time is on TVs and tablets: keep on-screen words big and centred.")
    small = [v["title"] for v in a.get("videos", []) if v.get("age_sample_small") and v.get("ages")]
    if small:
        out.append("Per-video ages come from a few signed-in viewers; don't base a decision on them"
                   f" ({len(small)} videos have too small a sample).")
    return out


def report(root: Path, brand: str, today: date | None = None, write: bool = True) -> dict[str, Any]:
    today = today or datetime.now(timezone.utc).date()
    ex = load_experiments(root, brand)
    vids = [v for v in videos(root, brand, today) if v["kind"] == "short"]
    froms = [str(e.get("from", "")) for e in ex["experiments"]]
    results = [compare(e, vids, froms) for e in ex["experiments"] if e.get("status") == "running"]
    out = {"as_of": str(today), "videos": len(vids), "experiments": results, "leaders": leaders(vids), "slots": by_slot(vids),
           "retention_goal": retention_goal(vids), "retention_now": retention_now(vids), "stayed": stayed(vids), "dropoffs": dropoffs(root, brand, vids),
           "monetization": monetization(root, brand, vids), "social": social(root, brand),
           "can_start": can_start(ex, today)[1], "audience": audience(root, brand),
           "reviewed": ex.get("reviewed", "")}
    if not write:
        return out
    d = root / "data" / brand
    d.mkdir(parents=True, exist_ok=True)
    if not experiments_path(root, brand).exists():
        experiments_path(root, brand).write_text(json.dumps(ex, indent=2) + "\n", encoding="utf-8")
    (d / "insights.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (d / "insights.md").write_text(markdown(out, ex), encoding="utf-8")
    return out


def markdown(out: dict[str, Any], ex: dict[str, Any]) -> str:
    m = out.get("monetization") or {}
    lines = [f"# What the numbers say ({out['as_of']})", "", "## Monetization", "",
             f"- Subscribers {m.get('subscribers')} of {m.get('subscribers_target')}; watch hours (365 d)"
             f" {m.get('watch_hours_365d')} of {m.get('watch_hours_target')}; views (365 d) {m.get('views_365d')}"
             f" (Shorts path: {m.get('shorts_views_target_90d'):,} in 90 days)",
             f"- Median % watched {m.get('median_pct_watched')}; subscribers per 1,000 views {m.get('subs_per_1k')}",
             "", "## Retention goal (the channel's main goal, the founder 2026-12-20)", ""]
    for g in out.get("retention_goal", []):
        if g["metric"] == "rewatch":
            lines.append(f"- {g['label']}: {g['at_now']} of the last {g['n']}")
        else:
            lines.append(f"- {g['label']}: median {g['median_last_10']}% over the last {g['n']} Shorts; target"
                         f" {g['now']}%+ now ({g['at_now']} of {g['n']} there), then {g['next']}%; breakouts sit at"
                         f" {g['viral']}")
    lines += ["- Every experiment and competitor lesson says which of these it moves, and the analyst reports whether"
              " it did.", "", "## Next changes, in order", ""] + [f"- {x}" for x in m.get("levers", [])] + ["",
             f"{out['videos']} published Shorts with settled numbers (tools/learn.py; experiments in"
             " experiments.json).", "", "## Running experiments", ""]
    changes = {e.get("id"): e.get("change", "") for e in ex["experiments"]}
    for r in out["experiments"]:
        lift = "" if r["lift"] is None else f", lift {r['lift']:+.0%}"
        lines.append(f"- **{r['id']}**: {changes.get(r['id'], '')}. {METRICS.get(r['metric'], r['metric'])}:"
                     f" before {r['before']} (n={r['before_n']}), after {r['after']} (n={r['after_n']}){lift}."
                     f" Verdict: **{r['verdict']}**.")
    if not out["experiments"]:
        lines.append("- none: the analyst should propose the next one")
    done = [e for e in ex["experiments"] if e.get("status") in ("kept", "undone")]
    if done:
        lines += ["", "## Decided (follow the kept ones)", ""]
        lines += [f"- {e.get('status')}: {e.get('change', '')}" for e in done]
    st = out.get("stayed") or {}
    lines += ["", f"## Stayed to watch (target {st.get('target', STAYED_TARGET)}%)", ""]
    if st.get("shorts"):
        lines.append(f"- {st['at_target']} of {len(st['shorts'])} Shorts at the target, {st.get('at_next_step')} at the"
                     f" next step ({st.get('next_step')}%); median {st['median']}%."
                     " Under the target, the first frame and the first line are the lever (docs/explainer-3d-brief.md,"
                     " Pre-render gate).")
        lines += [f"- {r['title']}: {r['stayed_pct']}% stayed, {r['views']} views" for r in st["shorts"]]
    else:
        lines.append("- no engagedViews yet (the next analytics run adds them)")
    lines += ["", "## Where viewers leave (retention curve)", ""]
    lines += [f"- {r['title']}: {r['start']}% at the start, {r['middle']}% at the middle, {r['end']}% at the end;"
              f" the hardest fall ({r['drop']} points) at {r['drop_at']}% of the video, during \"{r['line']}\""
              for r in out.get("dropoffs", [])] or ["- no retention curves yet (the next analytics run adds them)"]
    if out.get("dropoffs"):
        lines.append("- Rewrite or recut the line where the curve falls hardest in the next scripts of the same kind.")
    for k in ("best", "worst"):
        lines += ["", f"## {k.title()} Shorts by % watched", ""]
        lines += [f"- {v['title']}: {v['averageViewPercentage']}% watched, {v['views']} views, hook {v['hook']}"
                  for v in out["leaders"][k]] or ["- not enough data yet"]
    lines += ["", "## Facebook and Instagram Reels (same films)", ""]
    for r in out.get("social") or []:
        parts = [f"{p}: " + ", ".join(f"{k} {v}" for k, v in (r.get(p) or {}).items())
                 for p in ("facebook", "instagram") if r.get(p)]
        lines.append(f"- {r.get('video')}: " + "; ".join(parts))
    if not out.get("social"):
        lines.append("- no numbers yet (the next analytics run adds them once FB_PAGE_ACCESS_TOKEN can read insights)")
    au = out.get("audience") or {}
    lines += ["", f"## Who is watching ({au.get('window', 'last 28 days')}, Studio's Audience and Content tabs)", ""]
    if au:
        fmt = lambda xs, cut=0: ", ".join(f"{x['name'].removeprefix('age')} {x['pct']}%" for x in xs if x["pct"] >= cut)  # noqa: E731
        trend = "" if au.get("trend_pct") is None else f" ({au['trend_pct']:+d}%)"
        lines += [f"- Views: last 7 days {au['views_last_7d']}, the 7 before {au['views_prev_7d']}{trend};"
                  f" net subscribers (28 d) {au['subs_net_28d']}",
                  f"- Countries: {fmt(au['countries'][:8])}", f"- Ages: {fmt(au['ages'])}",
                  f"- Gender: {fmt(au['gender'])}", f"- Devices (watch time): {fmt(au['devices'])}",
                  f"- Traffic: {fmt(au['traffic'], 0.5)}", f"- Subscribed: {fmt(au['subscribed'])}"]
        for v in au.get("videos", []):
            note = " (age sample too small)" if v.get("age_sample_small") else ""
            lines.append(f"- {v['title']}: {v['views']} views, top country {v['top_country']} {v['top_country_pct']}%,"
                         f" ages {fmt(v['ages']) or 'hidden'}{note}")
        lines += ["", "What it means:"] + [f"- {x}" for x in au.get("levers", [])]
        if au.get("errors"):
            lines.append(f"- Refused by the API: {', '.join(sorted(au['errors']))}")
    else:
        lines.append("- no audience breakdowns yet (the next analytics run adds them)")
    lines += ["", f"New experiment: {out.get('can_start', '')}."]
    lines += ["", "## Publishing slots (UTC)", ""]
    lines += [f"- {r['slot']}: {r['n']} Shorts, median {r['views']} views, {r['averageViewPercentage']}% watched"
              for r in out.get("slots", [])] or ["- not enough data yet"]
    return "\n".join(lines) + "\n"


def needs_review(out: dict[str, Any], today: date) -> str:
    """Why the analyst should look now, or "" if not."""
    if not out.get("videos"):
        return ""
    fresh = [r["id"] for r in out["experiments"] if r["verdict"] in ("worked", "hurt", "no clear effect")]
    if fresh:
        return "verdict ready: " + ", ".join(fresh)
    try:
        last = date.fromisoformat(out.get("reviewed") or "")
    except ValueError:
        return "first review"
    return "daily review" if today - last >= timedelta(days=REVIEW_EVERY_DAYS) else ""


def ensure(hub: Any, root: Path, pol: dict[str, Any], open_tickets: list[dict[str, Any]],
           brand: str = BRAND, today: date | None = None) -> list[str]:
    """Open one learn ticket for the analyst when there is something to decide; one line per action."""
    if ((pol.get("roles") or {}).get(ROLE) or {}).get("enabled") is not True:
        return []
    if not (root / "data" / brand / "channel.json").exists() or not (root / "videos" / brand).is_dir():
        return []
    today = today or datetime.now(timezone.utc).date()
    out = report(root, brand, today, write=False)
    why = needs_review(out, today)
    if not why:
        return [f"learn: nothing to decide ({out['videos']} Shorts measured)"]
    if any(f"role:{ROLE}" in [x["name"] if isinstance(x, dict) else str(x) for x in t.get("labels") or []]
           and LABEL in [x["name"] if isinstance(x, dict) else str(x) for x in t.get("labels") or []]
           for t in open_tickets):
        return [f"learn: {why}; a learn ticket is already open"]
    body = "\n".join([
        f"**Role:** `role:{ROLE}`", "**Opened by:** the autopilot (`tools/learn.py`)", "**Parent:** none",
        "**Blocked by:** nothing", "", "## Goal",
        "> **The goal behind every change (the founder 2026-12-20):** raise the numbers in insights.md's Retention goal:"
        " stayed to watch (60%+ now, then 70 to 90%), average % viewed (70%+) and rewatches (over 100%). A new"
        " experiment measures stayed_pct or averageViewPercentage unless those already meet their targets, and"
        " says which one it moves and why the numbers point there. End your PR with one line per retention number:"
        " where it is, where it was a week ago, and what you changed to move it.", "",
        f"> Read `data/{brand}/insights.md` (run `python tools/learn.py report` first). For each experiment with a"
        f" verdict, set its status in `data/{brand}/experiments.json`: `kept` if it worked or had no clear effect"
        " and costs nothing, `undone` if it hurt (open a ticket for role:scriptwriter to undo it in"
        " docs/explainer-3d-brief.md). Then, only if insights.md says \"New experiment: a new experiment may start tomorrow\" (at most 2 trials"
        " at once, a week apart), add ONE new experiment:"
        " one change, a `from` date of tomorrow, one metric from tools/learn.py METRICS, the goal, and why the"
        " numbers suggest it (best and worst Shorts, publishing slots, the levers in insights.md). APPLY IT YOURSELF"
        " (founder 2026-12-16): edit docs/explainer-3d-brief.md (Retention rules) or brands/<brand>/voice.md"
        " (What we pick) in a pull request touching only those files and data/<brand>/; it is merged automatically"
        " once its checks pass. Use the whole Studio picture in insights.md (Who is watching: countries, ages,"
        " devices, traffic, the 7-day trend, and What it means), not only the per-video numbers (the founder 2026-12-19:"
        " the analytics agent steers filming, publishing and the rest of the system from the data, continuously)."
        " Topics: keep voice.md's Next up list led by what wins (best % stayed and % watched, the pillar that wins),"
        " and drop what loses. A slot move, after a slot experiment's verdict, goes in"
        f" data/{brand}/slots.json ({{\"short_slots_local\": [\"HH:MM\", ...], \"short_slots_weekend_local\": [...],"
        " \"why\": \"...\"}, London time, 1 to 4 each); it replaces config.yaml's slots and merges automatically."
        " Hand the change to role:scriptwriter as a ticket. Set"
        " `reviewed` to today. Never state a number that is not in insights.json.", "",
        "## Done when",
        "> experiments.json has every verdict recorded, `reviewed` is today, and any new experiment has its"
        " scriptwriter ticket", "", "## Why",
        f"> The founder's rule (2026-12-15): the channel improves itself from its numbers. {why}.", "",
        f"Claim it with `python tools/tickets.py claim <n> --role {ROLE}` before starting."])
    made = hub.api("issues", "-X", "POST", payload={"title": f"Learn from the numbers: {why}", "body": body,
                                                    "labels": ["ticket", f"role:{ROLE}", LABEL]})
    hub.record(made["number"], ROLE, "opened", why, to=ROLE)
    return [f"learn: {why}; opened #{made['number']} for role:{ROLE}"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure each change to our Shorts on YouTube")
    ap.add_argument("cmd", choices=["report"])
    ap.add_argument("--brand", default=BRAND)
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    out = report(a.root, a.brand)
    print((a.root / "data" / a.brand / "insights.md").read_text(encoding="utf-8"))
    return 0 if out is not None else 1


if __name__ == "__main__":
    sys.exit(main())
