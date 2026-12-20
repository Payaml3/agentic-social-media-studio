"""A scheduled Short filmed again replaces its old upload (founder 2026-12-20)."""
from datetime import datetime, timezone

import pytest

from channelkit import config, publish, refilm
from channelkit.video import Video

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def old_upload():
    v = Video.new("Why You Get Goosebumps", kind="short")
    v.move("fact_checked")
    v.write("publish.json", {"youtube_id": "OLD", "publish_at": "2026-12-21T16:30:00+00:00"})
    v.write("facebook.json", {"video_id": "fb1", "video_state": "SCHEDULED"})
    v.write("tiktok.json", {"publish_id": "tt1"})
    v.write("old_style.json", {"reason": "stock line"})
    v.write("hold.json", {"reason": "old film"})
    v.move("scheduled")
    return v


def test_prepare_queues_the_short_and_keeps_the_old_records():
    v = old_upload()
    got = refilm.prepare(v, "stock line in the film", now=NOW)
    v = Video.load(v.id)
    assert got["archived"] == ["facebook", "publish", "tiktok"]
    assert v.stage == "fact_checked"
    for name in ("publish.json", "facebook.json", "tiktok.json", "old_style.json", "hold.json"):
        assert not (v.dir / name).exists()
    assert refilm.is_refilm(v) and refilm.replaced_youtube_ids(v) == {"OLD"}


class FakeYT:
    def __init__(self, status):
        self.status, self.updated = status, None

    def videos(self):
        return self

    def list(self, **_):
        return self

    def update(self, part, body):
        self.updated = body
        return self

    def execute(self):
        return {"items": [{"status": dict(self.status)}]} if self.updated is None else {}


def test_withdraw_unschedules_the_old_upload():
    v = old_upload()
    refilm.prepare(v, "stock line", now=NOW)
    yt = FakeYT({"privacyStatus": "private", "publishAt": "2026-12-21T16:30:00Z", "selfDeclaredMadeForKids": False})
    assert refilm.withdraw(v, yt) == [{"youtube_id": "OLD", "state": "made private (unscheduled)"}]
    assert yt.updated["status"]["privacyStatus"] == "private" and "publishAt" not in yt.updated["status"]


def test_withdraw_leaves_an_already_private_upload():
    v = old_upload()
    refilm.prepare(v, "stock line", now=NOW)
    yt = FakeYT({"privacyStatus": "private"})
    assert refilm.withdraw(v, yt)[0]["state"] == "already private" and yt.updated is None


def test_the_old_upload_is_not_a_duplicate(monkeypatch):
    v = old_upload()
    refilm.prepare(v, "stock line", now=NOW)
    monkeypatch.setattr(publish, "channel_uploads", lambda yt, limit=200: [("OLD", "Why You Get Goosebumps #shorts")])
    assert publish.already_on_youtube(Video.load(v.id), yt=object()) is None
    monkeypatch.setattr(publish, "channel_uploads", lambda yt, limit=200: [("NEW", "Why You Get Goosebumps")])
    assert publish.already_on_youtube(Video.load(v.id), yt=object()) == "NEW"
