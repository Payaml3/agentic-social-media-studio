"""One Short at a time (the founder 2026-12-17): two Shorts went public together at 13:00 London."""
from datetime import datetime, timedelta, timezone

import pytest

from channelkit import config, policy, publish
from channelkit.video import Video

UTC = timezone.utc


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def scheduled(title, at, kind="short"):
    v = Video.new(title, kind=kind)
    v.write("publish.json", {"publish_at": at.isoformat()})
    v.move("scheduled")
    return v


THU = datetime(2026, 12, 17, 9, tzinfo=UTC)   # a Thursday, winter: London = UTC


def test_second_short_waits_for_a_spaced_slot():
    scheduled("first", datetime(2026, 12, 17, 16, 30, tzinfo=UTC))
    nxt = publish.next_slot(Video.new("second", kind="short"), after=THU)
    assert nxt == datetime(2026, 12, 17, 19, tzinfo=UTC)   # weekday slots 16:30 and 19:00 London


def test_three_shorts_never_share_or_crowd_a_slot():
    got = []
    for i in range(3):
        v = Video.new(f"short {i}", kind="short")
        when = publish.next_slot(v, after=THU)
        v.write("publish.json", {"publish_at": when.isoformat()})
        v.move("scheduled")
        got.append(when)
    assert len(set(got)) == 3
    for a in got:
        for b in got:
            assert a == b or abs(a - b) >= timedelta(hours=2.5)
        assert (a.hour, a.minute) in ((16, 30), (19, 0))   # the founder 2026-12-19, experiment slot-uk-afterschool


def test_the_channels_own_schedule_counts():
    on_channel = [datetime(2026, 12, 17, 16, 30, tzinfo=UTC), datetime(2026, 12, 17, 19, tzinfo=UTC)]
    nxt = publish.next_slot(Video.new("s", kind="short"), after=THU, taken=on_channel)
    assert nxt.date() > THU.date()


def test_friday_long_slot_is_kept_clear_of_shorts():
    fri = datetime(2026, 12, 18, 9, tzinfo=UTC)
    nxt = publish.next_slot(Video.new("s", kind="short"), after=fri)
    assert nxt.date() == fri.date() and abs(nxt - datetime(2026, 12, 18, 15, tzinfo=UTC)) >= timedelta(hours=4)
    assert nxt == datetime(2026, 12, 18, 19, tzinfo=UTC)   # 16:30 is too close to the 15:00 long video; 19:00 fits


def test_summer_slots_are_london_time():
    nxt = publish.next_slot(Video.new("s", kind="short"), after=datetime(2027, 7, 1, 6, tzinfo=UTC))
    assert nxt == datetime(2027, 7, 1, 15, 30, tzinfo=UTC)   # 16:30 BST


def test_weekends_start_late_morning():
    sat = datetime(2026, 12, 19, 6, tzinfo=UTC)
    first = publish.next_slot(Video.new("s1", kind="short"), after=sat)
    assert first == datetime(2026, 12, 19, 10, 30, tzinfo=UTC)   # 10:30 London on Saturday, not 16:30
    scheduled("s1", first)
    assert publish.next_slot(Video.new("s2", kind="short"), after=sat) == datetime(2026, 12, 19, 19, tzinfo=UTC)


def test_long_video_keeps_friday_15_utc():
    assert publish.next_slot(Video.new("long"), after=THU) == datetime(2026, 12, 18, 15, tzinfo=UTC)
