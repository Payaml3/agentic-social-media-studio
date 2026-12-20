"""The trend sweep ranks by each channel's own median and links every number to its source."""
from datetime import datetime, timezone

from channelkit import trends


def fake_api():
    # channel A: median 1,000 (a 9,000 video is a 9x outlier); channel B: median 100,000; channel C: too few videos
    chans = {"A": [1000, 900, 1100, 1000, 9000], "B": [100000, 90000, 110000, 120000], "C": [50, 60]}
    vids = {}
    for ch, views in chans.items():
        for i, v in enumerate(views):
            vids[f"{ch}{i}"] = (ch, v)

    def fetch(endpoint, p):
        if endpoint == "search":
            return {"items": [{"id": {"videoId": x}} for x in ["A4", "B0", "C0"]]}
        if endpoint == "videos":
            return {"items": [{"id": x, "snippet": {"title": f"Why {x}?", "channelId": vids[x][0],
                                                     "channelTitle": vids[x][0], "publishedAt": "2026-12-01T00:00:00Z"},
                               "statistics": {"viewCount": str(vids[x][1])}} for x in p["id"].split(",")]}
        if endpoint == "channels":
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU" + p["id"]}}}]}
        if endpoint == "playlistItems":
            ch = p["playlistId"][2:]
            return {"items": [{"contentDetails": {"videoId": f"{ch}{i}"}} for i in range(len(chans[ch]))]}
        raise AssertionError(endpoint)
    return fetch


def test_sweep_ranks_by_own_channel_median():
    res = trends.sweep(["why"], fetch=fake_api(), now=datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert [r["channel"] for r in res["ranked"]] == ["A", "B"]
    top = res["ranked"][0]
    assert top["outlier"] == 9.0 and top["channel_median"] == 1000
    assert top["source"] == "https://www.youtube.com/watch?v=A4"
    assert res["skipped_thin_channels"] == 1


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("MY_BRAND_YOUTUBE_API_KEY", raising=False)
    try:
        trends._http("search", {})
    except RuntimeError as e:
        assert "YOUTUBE_API_KEY" in str(e)
    else:
        raise AssertionError("expected an error")


def test_on_brand_keeps_english_questions_only():
    from channelkit.trends import on_brand
    assert on_brand("Why Is There a Hole in Your Plane Window?")
    assert on_brand("What Happens When You Open a Zip Bomb")
    assert not on_brand("NEVER forget your dog's 5th nail 🐶")
    assert not on_brand("김희선이 장혁만 보면 웃는 이유")
