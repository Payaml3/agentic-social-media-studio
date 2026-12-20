"""Old-style Shorts give up their slot to new-rules Shorts (the founder 2026-12-19)."""
from datetime import datetime, timedelta, timezone

import pytest

from channelkit import config, publish
from channelkit.video import Video

UTC = timezone.utc
NOW = datetime(2026, 12, 19, 20, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def scheduled(title, at, old=False):
    v = Video.new(title, kind="short")
    v.write("publish.json", {"youtube_id": "yt-" + title, "publish_at": at.isoformat()})
    v.move("scheduled")
    if old:
        v.write("old_style.json", {"reason": "test"})
    return v


def test_a_new_short_takes_the_earliest_old_style_slot():
    scheduled("old late", NOW + timedelta(hours=30), old=True)
    old = scheduled("old", NOW + timedelta(hours=22), old=True)
    got = publish.old_style_slot(Video.new("new", kind="short"), NOW + timedelta(days=2), now=NOW)
    assert got and got[0].id == old.id and got[1] == NOW + timedelta(hours=22)


def test_new_rules_shorts_keep_their_slots():
    scheduled("fine", NOW + timedelta(hours=22))
    assert publish.old_style_slot(Video.new("new", kind="short"), NOW + timedelta(days=2), now=NOW) is None


def test_a_slot_too_close_or_later_is_left_alone():
    scheduled("soon", NOW + timedelta(minutes=60), old=True)
    scheduled("after", NOW + timedelta(days=3), old=True)
    assert publish.old_style_slot(Video.new("new", kind="short"), NOW + timedelta(days=2), now=NOW) is None


def test_an_old_style_short_never_takes_another_ones_slot():
    scheduled("old", NOW + timedelta(hours=22), old=True)
    other = Video.new("also old", kind="short")
    other.write("old_style.json", {})
    assert publish.old_style_slot(other, NOW + timedelta(days=2), now=NOW) is None


def test_bump_moves_youtube_and_records_it(monkeypatch):
    old = scheduled("old", NOW + timedelta(hours=22), old=True)
    moved = []
    monkeypatch.setattr(publish, "move_youtube", lambda yt, vid, to: moved.append((vid, to)))
    to = NOW + timedelta(days=2)
    row = publish.bump_old_style(old, NOW + timedelta(hours=22), to, yt=None)
    assert moved == [("yt-old", to)] and row["youtube"] == "moved"
    rec = old.read("publish.json", {})
    assert rec["publish_at"] == to.isoformat() and rec["bumped_from"] == [(NOW + timedelta(hours=22)).isoformat()]
