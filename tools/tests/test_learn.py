import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import learn  # noqa: E402


def _video(root, name, created, yid, published="2026-12-01"):
    d = root / "videos" / "b" / name
    d.mkdir(parents=True)
    (d / "video.json").write_text(json.dumps({"title": name, "kind": "short", "created": created}))
    (d / "publish.json").write_text(json.dumps({"youtube_id": yid, "publish_at": published}))


def _setup(tmp_path, before, after):
    rows = []
    for i, pct in enumerate(before):
        _video(tmp_path, f"old{i}", f"2026-12-0{i + 1}", f"o{i}")
        rows.append({"video": f"o{i}", "views": 100, "averageViewPercentage": pct, "subscribersGained": 1})
    for i, pct in enumerate(after):
        _video(tmp_path, f"new{i}", f"2026-12-1{i + 6}", f"n{i}", published="2026-12-17")
        rows.append({"video": f"n{i}", "views": 100, "averageViewPercentage": pct, "subscribersGained": 2})
    (tmp_path / "data" / "b").mkdir(parents=True)
    (tmp_path / "data" / "b" / "channel.json").write_text(json.dumps({"per_video": rows}))
    ex = {"reviewed": "", "experiments": [{"id": "x", "change": "c", "from": "2026-12-16",
                                           "metric": "averageViewPercentage", "goal": "up", "status": "running"}]}
    (tmp_path / "data" / "b" / "experiments.json").write_text(json.dumps(ex))


def test_verdict_worked(tmp_path):
    _setup(tmp_path, [40, 42, 38], [60, 55, 58])
    out = learn.report(tmp_path, "b", date(2026, 12, 25))
    r = out["experiments"][0]
    assert r["before"] == 40 and r["after"] == 58 and r["verdict"] == "worked"
    assert (tmp_path / "data" / "b" / "insights.md").exists()
    assert learn.needs_review(out, date(2026, 12, 25)).startswith("verdict ready")


def test_waits_for_videos_and_settling(tmp_path):
    _setup(tmp_path, [40, 42, 38], [60, 55])
    out = learn.report(tmp_path, "b", date(2026, 12, 18))  # published 17th: not settled yet
    assert out["experiments"][0]["after_n"] == 0 and out["experiments"][0]["verdict"] == "waiting for videos"


def test_derived_ratios():
    assert learn.derive({"views": 200, "subscribersGained": 3})["subs_per_1k"] == 15.0


def test_ensure_opens_one_ticket(tmp_path):
    _setup(tmp_path, [40, 42, 38], [60, 55, 58])

    class Hub:
        made = []

        def api(self, *a, payload=None):
            self.made.append(payload)
            return {"number": 7}

        def record(self, *a, **k):
            pass

    pol = {"roles": {"publisher-analyst": {"enabled": True}}}
    hub = Hub()
    lines = learn.ensure(hub, tmp_path, pol, [], brand="b", today=date(2026, 12, 25))
    assert "opened #7" in lines[0] and "learn" in hub.made[0]["labels"]
    open_t = [{"labels": [{"name": "role:publisher-analyst"}, {"name": "learn"}]}]
    assert "already open" in learn.ensure(hub, tmp_path, pol, open_t, brand="b", today=date(2026, 12, 25))[0]
    assert not (tmp_path / "data" / "b" / "insights.json").exists()  # the autopilot only reads


def test_slots(tmp_path):
    _setup(tmp_path, [40, 42, 38], [60, 55, 58])
    out = learn.report(tmp_path, "b", date(2026, 12, 25))
    assert out["slots"] == [] or all("slot" in r for r in out["slots"])
    v = {"slot": "23:00", "metrics": {"views": 10, "averageViewPercentage": 50}}
    assert learn.by_slot([v, dict(v)])[0] == {"slot": "23:00", "n": 2, "views": 10.0, "averageViewPercentage": 50.0}


def test_monetization_levers_and_daily_review(tmp_path):
    _setup(tmp_path, [40, 42, 38], [60, 55, 58])
    out = learn.report(tmp_path, "b", date(2026, 12, 25))
    m = out["monetization"]
    assert m["subscribers_target"] == 1000 and m["median_pct_watched"] < learn.GOOD_PCT_WATCHED
    assert m["levers"][0].startswith("Retention first")
    assert "Monetization" in (tmp_path / "data" / "b" / "insights.md").read_text()
    out["experiments"] = []
    out["reviewed"] = "2026-12-24"
    assert learn.needs_review(out, date(2026, 12, 25)) == "daily review"
    out["reviewed"] = "2026-12-25"
    assert learn.needs_review(out, date(2026, 12, 25)) == ""


def test_stayed_to_watch_against_target(tmp_path):
    _video(tmp_path, "ears", "2026-12-16", "e")
    _video(tmp_path, "belly", "2026-12-16", "b")
    _video(tmp_path, "old", "2026-12-01", "o")
    (tmp_path / "data" / "b").mkdir(parents=True)
    rows = [{"video": "e", "views": 100, "engagedViews": 15}, {"video": "b", "views": 200, "engagedViews": 170},
            {"video": "o", "views": 50}]   # a row from before engagedViews was pulled
    (tmp_path / "data" / "b" / "channel.json").write_text(json.dumps({"per_video": rows}))
    out = learn.report(tmp_path, "b", date(2026, 12, 25))
    st = out["stayed"]
    assert st["target"] == 80 and st["at_target"] == 1 and st["next_step"] == 70 and st["at_next_step"] == 1 and st["median"] == 50.0
    assert [r["title"] for r in st["shorts"]] == ["ears", "belly"]
    md = (tmp_path / "data" / "b" / "insights.md").read_text()
    assert "15.0% stayed" in md
    # the founder 2026-12-20: retention is the main goal, reported first with its targets
    goal = {g["metric"]: g for g in out["retention_goal"]}
    assert goal["stayed_pct"]["median_last_10"] == 50.0 and goal["stayed_pct"]["at_now"] == 1
    assert "## Retention goal" in md and md.index("## Retention goal") < md.index("## Next changes")
    assert out["monetization"]["levers"][0].startswith("Stayed to watch first")
    assert learn.derive({"views": 0, "engagedViews": 0})["stayed_pct"] is None


def test_dropoffs_name_the_line_where_viewers_leave(tmp_path):
    import json
    import learn
    v = tmp_path / "videos" / "b" / "s1"; v.mkdir(parents=True)
    (v / "script.json").write_text(json.dumps({"beats": [{"text": "one two three four"}, {"text": "five six seven eight"}]}))
    d = tmp_path / "data" / "b"; d.mkdir(parents=True)
    curve = [[i / 10, 1.0 - (0.4 if i >= 7 else 0.02 * i)] for i in range(11)]
    (d / "channel.json").write_text(json.dumps({"retention": {"Y1": curve}}))
    rows = learn.dropoffs(tmp_path, "b", [{"id": "s1", "title": "T", "youtube_id": "Y1"}])
    assert rows[0]["drop_at"] == 70 and rows[0]["line"] == "five six seven eight" and rows[0]["start"] == 100


def test_a_new_experiment_waits_for_a_free_trial_and_a_week():
    from datetime import date
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("learn", pathlib.Path(__file__).resolve().parents[1] / "learn.py")
    learn = importlib.util.module_from_spec(spec); spec.loader.exec_module(learn)
    ex = {"experiments": [{"from": "2026-12-16", "status": "running"}, {"from": "2026-12-18", "status": "running"}]}
    assert learn.can_start(ex, date(2026, 12, 30))[0] is False
    ex["experiments"][1]["status"] = "kept"
    ok, why = learn.can_start(ex, date(2026, 12, 20))
    assert not ok and "4 days ago" in why
    assert learn.can_start(ex, date(2026, 12, 23))[0] is True


def test_audience_section_and_levers(tmp_path):
    d = tmp_path / "data" / "b"
    d.mkdir(parents=True)
    (tmp_path / "videos" / "b" / "v1").mkdir(parents=True)
    (tmp_path / "videos" / "b" / "v1" / "publish.json").write_text(json.dumps({"youtube_id": "Y1"}))
    (tmp_path / "videos" / "b" / "v1" / "video.json").write_text(json.dumps({"title": "Belly button"}))
    days = [{"day": f"2026-12-{i:02d}", "views": 100 if i < 12 else 300, "subscribersGained": 1, "subscribersLost": 0}
            for i in range(5, 19)]
    (d / "channel.json").write_text(json.dumps({"per_video": [{"video": "Y1", "views": 2158}], "audience": {
        "start": "2026-11-20", "end": "2026-12-18", "daily": days,
        "countries": [{"country": "GB", "views": 16}, {"country": "US", "views": 11}, {"country": "PH", "views": 73}],
        "ages": [{"ageGroup": "age13-17", "viewerPercentage": 19.8}, {"ageGroup": "age18-24", "viewerPercentage": 8.6},
                 {"ageGroup": "age35-44", "viewerPercentage": 27.8}],
        "gender": [{"gender": "female", "viewerPercentage": 45.6}],
        "devices": [{"deviceType": "MOBILE", "estimatedMinutesWatched": 63}, {"deviceType": "TV", "estimatedMinutesWatched": 16},
                    {"deviceType": "TABLET", "estimatedMinutesWatched": 16}, {"deviceType": "DESKTOP", "estimatedMinutesWatched": 5}],
        "traffic": [{"insightTrafficSourceType": "SHORTS", "views": 943}, {"insightTrafficSourceType": "YT_SEARCH", "views": 57}],
        "subscribed": [{"subscribedStatus": "SUBSCRIBED", "views": 1}, {"subscribedStatus": "UNSUBSCRIBED", "views": 99}],
        "videos": {"Y1": {"countries": [{"country": "US", "views": 383}],
                          "ages": [{"ageGroup": "age13-17", "viewerPercentage": 58.9}]}}}}))
    a = learn.audience(tmp_path, "b")
    assert a["traffic"][0] == {"name": "SHORTS", "pct": 94.3}
    assert a["views_last_7d"] == 2100 and a["views_prev_7d"] == 700 and a["trend_pct"] == 200
    assert a["videos"][0]["title"] == "Belly button" and a["videos"][0]["age_sample_small"]
    text = " ".join(a["levers"])
    assert "Shorts feed" in text and "18 to 24" in text and "subscribers" in text and "TVs and tablets" in text
    assert "too small a sample" in text
    assert learn.audience(tmp_path / "nothing", "b") == {}


def test_slot_override(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from channelkit import config
    cfg = {"publishing": {"short_slots_local": ["16:30", "19:00"], "short_slots_weekend_local": ["10:30"]}}
    f = tmp_path / "slots.json"
    f.write_text(json.dumps({"short_slots_local": ["17:00", "20:00"], "short_slots_weekend_local": ["25:00"]}))
    config.apply_slot_override(cfg, f)
    assert cfg["publishing"]["short_slots_local"] == ["17:00", "20:00"]
    assert cfg["publishing"]["short_slots_weekend_local"] == ["10:30"]   # a bad time is ignored
    f.write_text("not json")
    config.apply_slot_override(cfg, f)
    assert cfg["publishing"]["short_slots_local"] == ["17:00", "20:00"]


def test_analytics_due(tmp_path):
    from datetime import datetime, timezone
    import analytics_due
    (tmp_path / "data" / "b").mkdir(parents=True)
    now = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    assert analytics_due.due(tmp_path, "b", now)
    (tmp_path / "data" / "b" / "channel.json").write_text(json.dumps({"as_of": "2026-12-18"}))
    assert analytics_due.due(tmp_path, "b", now)
    assert not analytics_due.due(tmp_path, "b", now.replace(hour=5))
    (tmp_path / "data" / "b" / "channel.json").write_text(json.dumps({"as_of": "2026-12-19"}))
    assert not analytics_due.due(tmp_path, "b", now)
