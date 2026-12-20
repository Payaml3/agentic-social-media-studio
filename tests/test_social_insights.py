from types import SimpleNamespace

from channelkit import social_insights as si


def _video(vid, files):
    return SimpleNamespace(id=vid, read=lambda n, default=None: files.get(n, default))


def test_collect_reads_facebook_and_instagram_and_keeps_refused_metrics():
    calls = []

    def get(path, params):
        calls.append((path, params["metric"]))
        if "," in params["metric"] and "video_insights" in path:
            raise RuntimeError("100: invalid metric")           # one retired name refuses the whole list
        if params["metric"] == "fb_reels_total_plays":
            raise RuntimeError("100: fb_reels_total_plays is not valid")
        names = params["metric"].split(",")
        return {"data": [{"name": n, "values": [{"value": 7}]} for n in names]}

    vids = [_video("a", {"facebook.json": {"video_id": "11"}, "instagram.json": {"media_id": "22"}}),
            _video("b", {}),                                       # on neither: left out
            _video("c", {"instagram.json": {"skipped": "posted by hand"}})]
    out = si.collect(vids, get, get)
    assert [r["video"] for r in out["per_video"]] == ["a"]
    row = out["per_video"][0]
    assert row["facebook"]["blue_reels_play_count"] == 7 and "fb_reels_total_plays" not in row["facebook"]
    assert row["instagram"]["views"] == 7 and row["instagram"]["ig_reels_avg_watch_time"] == 7
    assert list(out["errors"]) == ["facebook fb_reels_total_plays"]
    assert ("/22/insights", ",".join(si.IG_METRICS)) in calls      # Instagram answered in one call


def test_snapshot_skips_without_a_token(monkeypatch):
    from channelkit import config
    monkeypatch.setattr(config, "secret", lambda k: None)
    assert si.snapshot([])["skipped"]
