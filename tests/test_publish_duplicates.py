"""One video never goes to YouTube twice (founder 2026-12-17)."""
import json
from pathlib import Path

from channelkit import publish


class FakeVideo:
    kind = "short"

    def __init__(self, root: Path, title: str, files: dict | None = None):
        self.dir = root
        self.title = title
        for name, data in (files or {}).items():
            (root / name).write_text(json.dumps(data))
        self.moved = []

    def read(self, name, default=None):
        p = self.dir / name
        return json.loads(p.read_text()) if p.exists() else default

    def write(self, name, data):
        (self.dir / name).write_text(json.dumps(data))

    def move(self, stage, note=""):
        self.moved.append(stage)


class _Req:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class FakeYouTube:
    def __init__(self, titles):
        self.pages = [titles[i:i + 2] for i in range(0, len(titles), 2)] or [[]]
        self.inserted = False

    def channels(self):
        outer = self

        class C:
            def list(self, **_):
                return _Req({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        return C()

    def playlistItems(self):
        outer = self

        class P:
            def list(self, pageToken=None, **_):
                n = int(pageToken or 0)
                items = [{"snippet": {"title": t, "resourceId": {"videoId": vid}}} for vid, t in outer.pages[n]]
                resp = {"items": items}
                if n + 1 < len(outer.pages):
                    resp["nextPageToken"] = str(n + 1)
                return _Req(resp)
        return P()

    def videos(self):
        outer = self

        class V:
            def insert(self, **_):
                outer.inserted = True
                raise AssertionError("must not upload")
        return V()


def test_norm_title_ignores_emoji_case_and_shorts_tag():
    assert publish.norm_title("Why Your Ears Make Wax 👂 #Shorts") == publish.norm_title("why your ears make wax?")


def test_publish_json_stops_a_second_upload(tmp_path):
    v = FakeVideo(tmp_path, "Why Your Ears Make Wax", {"publish.json": {"youtube_id": "abc"}})
    r = publish.publish(v, live=True)
    assert r["uploaded"] is False and r["already_uploaded"] is True and r["youtube_id"] == "abc"


def test_title_found_on_later_page_of_the_channel(tmp_path):
    yt = FakeYouTube([("a", "Other"), ("b", "Another"), ("q4L", "Why Your Ears Make Wax 👂 #Shorts")])
    v = FakeVideo(tmp_path, "Why your ears make wax?", {"package.json": {"title": "Why Your Ears Make Wax 👂"}})
    assert publish.already_on_youtube(v, yt) == "q4L"


def test_live_publish_records_the_existing_upload_and_skips(tmp_path, monkeypatch):
    yt = FakeYouTube([("q4L", "Why Your Ears Make Wax 👂 #Shorts")])
    monkeypatch.setattr(publish, "_youtube", lambda *a, **k: yt)
    monkeypatch.setattr(publish.policy, "publish_decision", lambda v: (True, "ok"))
    monkeypatch.setattr(publish.policy, "disclosure_needed", lambda v: False)
    monkeypatch.setattr(publish, "next_slot", lambda v, **k: publish.datetime(2026, 12, 18, tzinfo=publish.timezone.utc))
    import channelkit.mascot_ar as mascot_ar
    media = tmp_path / "short.mp4"
    media.write_bytes(b"x")
    monkeypatch.setattr(mascot_ar, "platform_file", lambda v, p: media)
    monkeypatch.setattr(publish, "description", lambda v, pkg=None: "")
    v = FakeVideo(tmp_path, "Why Your Ears Make Wax")
    r = publish.publish(v, live=True)
    assert r["uploaded"] is False and r["already_uploaded"] is True and r["youtube_id"] == "q4L"
    assert not yt.inserted
    assert v.read("publish.json")["youtube_id"] == "q4L"


def test_a_new_title_is_not_a_duplicate(tmp_path):
    yt = FakeYouTube([("q4L", "Why Your Ears Make Wax 👂 #Shorts")])
    assert publish.already_on_youtube(FakeVideo(tmp_path, "Why Your Farts Stink"), yt) is None
