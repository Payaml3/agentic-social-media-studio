"""Already-scheduled Shorts move onto the current slots (founder 2026-12-19), on the same London day."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

from channelkit import config
from channelkit.video import Video

UTC = timezone.utc
spec = importlib.util.spec_from_file_location("reschedule", Path(__file__).resolve().parents[1] / "tools" / "reschedule.py")
reschedule = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reschedule)


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def scheduled(title, at):
    v = Video.new(title, kind="short")
    v.write("publish.json", {"publish_at": at.isoformat(), "youtube_id": "x"})
    v.move("scheduled")
    return v


def test_an_old_saturday_slot_moves_to_late_morning():
    burp = scheduled("burp", datetime(2026, 12, 19, 13, tzinfo=UTC))
    scheduled("snore", datetime(2026, 12, 19, 19, tzinfo=UTC))
    got = reschedule.plan(now=datetime(2026, 12, 19, 6, 30, tzinfo=UTC))
    assert [(p["video"].id, p["to"]) for p in got] == [(burp.id, datetime(2026, 12, 19, 10, 30, tzinfo=UTC))]


def test_shorts_on_a_slot_or_too_soon_stay():
    scheduled("ok", datetime(2026, 12, 19, 19, tzinfo=UTC))
    scheduled("soon", datetime(2026, 12, 19, 13, tzinfo=UTC))
    assert reschedule.plan(now=datetime(2026, 12, 19, 12, 50, tzinfo=UTC)) == []


def test_no_free_slot_on_its_day_is_reported_not_moved():
    scheduled("a", datetime(2026, 12, 19, 10, 30, tzinfo=UTC))
    scheduled("b", datetime(2026, 12, 19, 19, tzinfo=UTC))
    c = scheduled("c", datetime(2026, 12, 19, 13, tzinfo=UTC))
    got = reschedule.plan(now=datetime(2026, 12, 19, 6, tzinfo=UTC))
    assert [(p["video"].id, p["to"]) for p in got] == [(c.id, None)]
