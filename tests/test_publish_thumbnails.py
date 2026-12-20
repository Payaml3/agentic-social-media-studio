"""A Short's cover reaches YouTube: set after processing, retried after a refusal (founder 2026-12-17)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys
import types

import pytest

from channelkit import publish


@pytest.fixture(autouse=True)
def _no_google_client(monkeypatch):
    http = types.SimpleNamespace(MediaFileUpload=lambda path: path)
    monkeypatch.setitem(sys.modules, "googleapiclient", types.SimpleNamespace(http=http))
    monkeypatch.setitem(sys.modules, "googleapiclient.http", http)


class FakeVideo:
    kind = "short"

    def __init__(self, root: Path, vid: str, record: dict | None, cover: bool = True):
        self.dir = root / vid
        self.dir.mkdir()
        self.id = vid
        if record is not None:
            (self.dir / "publish.json").write_text(json.dumps(record))
        if cover:
            (self.dir / "cover.png").write_bytes(b"png")

    def read(self, name, default=None):
        p = self.dir / name
        return json.loads(p.read_text()) if p.exists() else default

    def write(self, name, data):
        (self.dir / name).write_text(json.dumps(data))


class _Req:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class FakeYouTube:
    def __init__(self, statuses=("succeeded",), refuse=None):
        self.statuses = list(statuses)
        self.refuse = refuse
        self.set_calls = []

    def videos(self):
        outer = self

        class V:
            def list(self, **_):
                st = outer.statuses.pop(0) if len(outer.statuses) > 1 else outer.statuses[0]
                return _Req(lambda: {"items": [{"processingDetails": {"processingStatus": st}}]})
        return V()

    def thumbnails(self):
        outer = self

        class T:
            def set(self, videoId, media_body):
                def run():
                    outer.set_calls.append(videoId)
                    if outer.refuse:
                        raise RuntimeError(outer.refuse)
                    return {}
                return _Req(run)
        return T()


def test_cover_is_set_only_after_processing(tmp_path):
    yt = FakeYouTube(["processing", "processing", "succeeded"])
    slept = []
    v = FakeVideo(tmp_path, "a", None)
    assert publish.set_thumbnail(v, "yt1", yt, sleep=slept.append) == "set after processing (cover.png)"
    assert yt.set_calls == ["yt1"] and len(slept) == 2


def test_still_processing_leaves_it_pending(tmp_path):
    yt = FakeYouTube(["processing"])
    v = FakeVideo(tmp_path, "a", None)
    assert publish.set_thumbnail(v, "yt1", yt, wait=30, sleep=lambda s: None).startswith("pending")
    assert yt.set_calls == []


def test_retry_picks_refused_and_early_set_covers_newest_first(tmp_path):
    old = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    vids = [
        FakeVideo(tmp_path, "done", {"youtube_id": "d", "publish_at": "2026-12-17", "thumbnail": "set after processing (cover.png)"}),
        FakeVideo(tmp_path, "early", {"youtube_id": "e", "publish_at": "2026-12-16", "thumbnail": "set (cover.png)"}),
        FakeVideo(tmp_path, "refused", {"youtube_id": "r", "publish_at": "2026-12-15", "thumbnail": "refused: 429",
                                        "thumbnail_tried_at": old, "thumbnail_tries": 1}),
        FakeVideo(tmp_path, "recent", {"youtube_id": "x", "publish_at": "2026-12-18", "thumbnail": "refused: 429",
                                       "thumbnail_tried_at": datetime.now(timezone.utc).isoformat()}),
        FakeVideo(tmp_path, "nocover", {"youtube_id": "n", "publish_at": "2026-12-18"}, cover=False),
    ]
    yt = FakeYouTube()
    out = publish.retry_thumbnails(vids, live=True, yt=yt)
    assert yt.set_calls == ["e", "r"]
    assert [o["id"] for o in out] == ["early", "refused"]
    assert vids[2].read("publish.json")["thumbnail_tries"] == 2
    assert vids[1].read("publish.json")["thumbnail"].startswith("set after processing")


def test_a_429_stops_the_run(tmp_path):
    vids = [FakeVideo(tmp_path, f"v{i}", {"youtube_id": f"y{i}", "publish_at": f"2026-12-1{i}"}) for i in range(3)]
    yt = FakeYouTube(refuse="HttpError 429 too many thumbnails")
    out = publish.retry_thumbnails(vids, live=True, yt=yt)
    assert len(out) == 1 and out[0]["thumbnail"].startswith("refused")
    assert not publish.thumbnail_pending(vids[2].read("publish.json"))   # just tried: waits 6 hours


def test_dry_run_touches_nothing(tmp_path):
    v = FakeVideo(tmp_path, "a", {"youtube_id": "y", "thumbnail": "refused: 429"})
    assert publish.retry_thumbnails([v], live=False) == [{"id": "a", "youtube_id": "y", "would_set": True}]
    assert "thumbnail_tries" not in v.read("publish.json")
