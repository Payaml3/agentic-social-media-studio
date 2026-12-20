"""The competitor watch measures the winners with sourced numbers, and its guard keeps the pipeline from churning."""
from datetime import datetime, timezone

from channelkit import competitors as cp

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def fake_api():
    # channel Z: four Shorts (one a 10x outlier) and one long video; the niche search finds one big Short of channel Z
    vids = {"z0": ("Z", 100, "PT30S", "How gum works 😮", "2026-12-14T00:00:00Z"),
            "z1": ("Z", 120, "PT40S", "Why cats purr 😳", "2026-12-12T00:00:00Z"),
            "z2": ("Z", 80, "PT35S", "Why ice floats? 🤔", "2026-12-01T00:00:00Z"),
            "z3": ("Z", 1100, "PT50S", "Why do we yawn?", "2026-12-15T00:00:00Z"),
            "z4": ("Z", 999999, "PT12M", "A long one", "2026-12-15T00:00:00Z"),
            "n0": ("Z", 500000, "PT45S", "What happens if you never sleep? 😨", "2026-12-15T00:00:00Z"),
            "n1": ("Z", 900000, "PT20S", "Gaming montage", "2026-12-15T00:00:00Z")}

    def fetch(endpoint, p):
        if endpoint == "channels":
            return {"items": [{"id": "Z", "snippet": {"title": "Zed"}, "statistics": {"subscriberCount": "5000"},
                               "contentDetails": {"relatedPlaylists": {"uploads": "UUZ"}}}]}
        if endpoint == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": x}} for x in ["z0", "z1", "z2", "z3", "z4"]]}
        if endpoint == "search":
            assert p["topicId"] == cp.KNOWLEDGE
            return {"items": [{"id": {"videoId": x}} for x in ["n0", "n1"]]}
        if endpoint == "videos":
            return {"items": [{"id": x, "snippet": {"title": vids[x][3], "channelId": vids[x][0], "channelTitle": "Zed",
                                                     "publishedAt": vids[x][4]},
                               "statistics": {"viewCount": str(vids[x][1])},
                               "contentDetails": {"duration": vids[x][2]}} for x in p["id"].split(",")]}
        raise AssertionError(endpoint)
    return fetch


def test_seconds():
    assert cp.seconds("PT1M5S") == 65 and cp.seconds("PT45S") == 45 and cp.seconds("PT1H") == 3600 and cp.seconds("") == 0


def test_channel_profile_counts_only_shorts_and_scores_outliers():
    prof = cp.channel_profile("@zed", fake_api(), NOW)
    assert prof["recent_uploads"] == 5 and prof["recent_shorts"] == 4      # the 12-minute video is not a Short
    assert prof["median_views"] == 110 and prof["top"][0]["outlier"] == 10.0
    assert prof["top"][0]["source"] == "https://www.youtube.com/shorts/z3"
    assert prof["titles"]["emoji"] == 0.75 and prof["shorts_per_day_14d"] == round(3 / 14, 2)


def test_breakouts_keep_on_brand_shorts_over_the_floor():
    out = cp.niche_breakouts(["why"], fake_api(), NOW)
    assert [b["source"] for b in out] == ["https://www.youtube.com/shorts/n0"]   # the montage isn't a question


def test_guard_needs_evidence_then_respects_experiments():
    ev = [{"seen": d, "channel": c, "source": s} for d, c, s in
          [("2026-12-16", "@a", "x1"), ("2026-12-16", "@b", "x2"), ("2026-12-17", "@a", "x3")]]
    lesson = {"id": "title-emoji", "area": "titles", "lesson": "emoji", "evidence": ev[:2], "status": "open"}
    assert cp.guard(lesson, [], [lesson])[0] == "watching"
    lesson["evidence"] = ev
    assert cp.guard(lesson, [], [lesson])[0] == "ready"
    busy = [{"id": "t", "change": "Shorter video titles with an emoji", "status": "running"}]
    assert cp.guard(lesson, busy, [lesson])[0] == "wait"
    assert cp.guard(lesson, [{"id": "t", "areas": ["titles"], "status": "undone"}], [lesson])[0] == "blocked"
    assert cp.guard(dict(lesson, contradicts=["k"]), [{"id": "k", "change": "x", "status": "kept"}], [lesson])[0] == "blocked"
    assert cp.guard(dict(lesson, area="cadence"), [], [lesson])[0] == "blocked"     # the founder's call
    full = [{"id": f"e{i}", "change": "voice", "status": "running"} for i in range(cp.MAX_RUNNING)]
    assert cp.guard(lesson, full, [lesson])[0] == "wait"


def test_one_competitor_trial_at_a_time():
    ev = [{"seen": f"2026-12-1{i}", "channel": f"@c{i}", "source": f"s{i}"} for i in range(3)]
    a = {"id": "a", "area": "captions", "lesson": "x", "evidence": ev, "status": "applied",
         "applied": {"experiment": "fa-a"}}
    b = {"id": "b", "area": "titles", "lesson": "y", "evidence": ev, "status": "open"}
    exp = [cp.experiment_for(a, "2026-12-17")]
    assert exp[0]["metric"] == "averageViewPercentage" and exp[0]["areas"] == ["captions"]
    assert cp.guard(b, exp, [a, b])[0] == "wait"
    assert cp.guard(b, [dict(exp[0], status="kept")], [a, b])[0] == "ready"


def test_areas_of_reads_the_seeded_experiments():
    assert {"length", "ending", "hook"} <= cp.areas_of({"change": "About 35 s, answer within 12 s, loop ending,"
                                                                  " hook at 0:00 on the moving film"})
    assert cp.areas_of({"change": "Funnier, slightly gross everyday-body topics first"}) == {"topics"}


def test_at_most_two_trials_run_at_once():
    from channelkit import competitors as cp
    exps = [{"id": "a", "from": "2026-12-16", "status": "running"},
            {"id": "b", "from": "2026-12-16", "status": "running"},     # same day: the same trial
            {"id": "c", "from": "2026-12-18", "status": "running"},
            {"id": "d", "from": "2026-12-10", "status": "kept"}]
    assert cp.running_trials(exps) == ["2026-12-16", "2026-12-18"]
    state, why = cp.guard({"id": "x", "area": "hook", "lesson": "l"}, exps, [])
    assert state == "wait" and "2 trials already running" in why
