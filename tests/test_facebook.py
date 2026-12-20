"""Facebook Reels: request shapes, the YouTube slot, the AI label and the duplicate guards, without network."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from channelkit import facebook, policy, publish

NOW = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)


class FakeVideo:
    kind = "short"
    id = "20261217-x"
    title = "Why do your fingers wrinkle in water?"

    def __init__(self, root: Path, files: dict | None = None):
        self.dir = root
        (root / "render").mkdir(exist_ok=True)
        for name, data in (files or {}).items():
            (root / name).write_text(json.dumps(data))

    def read(self, name, default=None):
        p = self.dir / name
        return json.loads(p.read_text()) if p.exists() else default

    def write(self, name, data):
        (self.dir / name).write_text(json.dumps(data))


def test_finish_params_schedule_at_the_youtube_slot_with_the_ai_label():
    p = facebook.finish_params("cap", True, NOW + timedelta(hours=3), now=NOW)
    assert p["video_state"] == "SCHEDULED" and p["is_ai_generated"] is True
    assert p["scheduled_publish_time"] == int((NOW + timedelta(hours=3)).timestamp())
    assert p["upload_phase"] == "finish" and p["description"] == "cap"


@pytest.mark.parametrize("at", [None, NOW - timedelta(hours=1), NOW + timedelta(minutes=5)])
def test_finish_params_publish_now_when_the_slot_is_past_or_too_close(at):
    p = facebook.finish_params("cap", False, at, now=NOW)
    assert p["video_state"] == "PUBLISHED" and "scheduled_publish_time" not in p


def test_spec_refusal_codes():
    assert facebook.spec_refusal("100/1363128: duration not supported")
    assert not facebook.spec_refusal("190: Invalid OAuth 2.0 Access Token")


def test_post_runs_start_upload_finish(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x" * 100)
    monkeypatch.setenv("FB_PAGE_ID", "P"); monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T")
    calls = []
    def post(path, token, data):
        calls.append((path, data))
        return {"video_id": "V"} if data.get("upload_phase") == "start" else {"success": True, "post_id": "PP"}
    monkeypatch.setattr(facebook, "_post", post)
    monkeypatch.setattr(facebook, "_upload", lambda vid, tok, p: calls.append(("upload", vid)))
    monkeypatch.setattr(facebook, "wait_uploaded", lambda vid, tok: {})
    out = facebook.post(f, "caption", ai=True, publish_at=datetime.now(timezone.utc) + timedelta(hours=2))
    assert [c[0] for c in calls] == ["/P/video_reels", "upload", "/P/video_reels"]
    fin = calls[2][1]
    assert fin["video_id"] == "V" and fin["is_ai_generated"] is True and fin["video_state"] == "SCHEDULED"
    assert out["video_id"] == "V" and out["post_id"] == "PP"


def _ready(monkeypatch, tmp_path, files):
    v = FakeVideo(tmp_path, files)
    (v.dir / "render" / "short-instagram.mp4").write_bytes(b"x")
    monkeypatch.setattr(policy, "publish_decision", lambda v: (True, "QA passed"))
    monkeypatch.setattr(policy, "disclosure_needed", lambda v: True)
    return v


def test_waits_for_the_youtube_upload(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}})
    assert "waiting for the YouTube upload" in publish.facebook_publish(v, live=True)["reason"]


def test_dry_run_uses_the_instagram_caption_and_slot(monkeypatch, tmp_path):
    at = (datetime.now(timezone.utc) + timedelta(hours=4)).replace(microsecond=0)
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "Wrinkly fingers #science"},
                                       "publish.json": {"youtube_id": "Y", "publish_at": at.isoformat()}})
    r = publish.facebook_publish(v)
    assert r["dry_run"] and r["media"] == "short-instagram.mp4"
    assert r["description"].startswith("Why do your fingers wrinkle in water?") and "Wrinkly" not in r["description"]
    assert "#science" in r["description"] and r["is_ai_generated"] is True
    assert r["video_state"] == "SCHEDULED" and r["scheduled_publish_time"] == int(at.timestamp())


def test_not_connected_is_a_no_op(monkeypatch, tmp_path):
    monkeypatch.delenv("FB_PAGE_ID", raising=False); monkeypatch.delenv("FB_PAGE_ACCESS_TOKEN", raising=False)
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}, "publish.json": {"youtube_id": "Y"}})
    r = publish.facebook_publish(v, live=True)
    assert r.get("not_connected") and not (tmp_path / "facebook.json").exists()


def test_never_twice(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}, "publish.json": {"youtube_id": "Y"},
                                       "facebook.json": {"video_id": "V1"}})
    monkeypatch.setattr(facebook, "post", lambda *a, **k: pytest.fail("uploaded twice"))
    assert publish.facebook_publish(v, live=True)["already_uploaded"]


def test_a_reel_already_on_the_page_is_recorded_not_uploaded(monkeypatch, tmp_path):
    monkeypatch.setenv("FB_PAGE_ID", "P"); monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T")
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "Wrinkly fingers! #science"},
                                       "publish.json": {"youtube_id": "Y"}})
    monkeypatch.setattr(facebook, "page_reels", lambda tok, page: [("V9", "why do your fingers wrinkle in water? #science")])
    monkeypatch.setattr(facebook, "post", lambda *a, **k: pytest.fail("uploaded twice"))
    r = publish.facebook_publish(v, live=True)
    assert r["already_uploaded"] and v.read("facebook.json")["video_id"] == "V9"


def test_a_film_facebook_cannot_take_is_recorded_once(monkeypatch, tmp_path):
    monkeypatch.setenv("FB_PAGE_ID", "P"); monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T")
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}, "publish.json": {"youtube_id": "Y"}})
    monkeypatch.setattr(facebook, "page_reels", lambda tok, page: [])
    def refuse(*a, **k):
        raise facebook.FacebookError("100/1363128: duration not supported")
    monkeypatch.setattr(facebook, "post", refuse)
    r = publish.facebook_publish(v, live=True)
    assert r["skipped"] and "skipped" in v.read("facebook.json")


def test_ai_flags_cover_facebook(monkeypatch, tmp_path):
    v = FakeVideo(tmp_path, {"package.json": {"description": "cap"}})
    assert publish.facebook_reel(v, True)["is_ai_generated"] is True


def test_backfill_posts_one_per_run_oldest_first(monkeypatch, tmp_path):
    vids = []
    for i, at in enumerate(["2026-12-16T13:00:00+00:00", "2026-12-11T23:00:00+00:00"]):
        d = tmp_path / str(i); d.mkdir()
        v = FakeVideo(d, {"publish.json": {"youtube_id": "Y", "publish_at": at}}); v.id = f"v{i}"
        vids.append(v)
    monkeypatch.setattr("channelkit.video.all_videos", lambda: vids)
    posted = []
    monkeypatch.setattr(publish, "facebook_publish", lambda v, live=False: posted.append(v.id) or {"uploaded": True})
    out = publish.facebook_backfill(live=True, limit=1, restore=lambda v: tmp_path / "f.mp4")
    assert posted == ["v1"] and out == [{"video": "v1", "uploaded": True}]


def test_backfill_passes_over_a_video_with_no_film(monkeypatch, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"; a.mkdir(); b.mkdir()
    va = FakeVideo(a, {"publish.json": {"publish_at": "2026-12-10T00:00:00+00:00"}}); va.id = "a"
    vb = FakeVideo(b, {"publish.json": {"publish_at": "2026-12-12T00:00:00+00:00"}}); vb.id = "b"
    done = tmp_path / "c"; done.mkdir()
    vc = FakeVideo(done, {"publish.json": {}, "facebook.json": {"video_id": "1"}}); vc.id = "c"
    monkeypatch.setattr("channelkit.video.all_videos", lambda: [va, vb, vc])
    monkeypatch.setattr(publish, "facebook_publish", lambda v, live=False: {"uploaded": True})
    out = publish.facebook_backfill(live=True, limit=1, restore=lambda v: None if v.id == "a" else tmp_path / "f.mp4")
    assert [(r["video"], r["uploaded"]) for r in out] == [("a", False), ("b", True)]


def test_social_caption_is_the_question_credits_and_a_few_hashtags(monkeypatch, tmp_path):
    from channelkit import config
    monkeypatch.setattr(config, "load", lambda: {"publishing": {"social_hashtags": ["#science", "weirdfacts", "#brand"]}})
    v = FakeVideo(tmp_path, {"package.json": {"title": "Why do fingers wrinkle? #Shorts", "description":
        "Long YouTube text. Sources: https://example.org/x\n#shorts #skin #science #body #water #hands #more"}})
    (tmp_path / "credits.txt").write_text("Anatomy: Z-Anatomy (CC BY-SA 4.0)\n")
    cap = publish.social_caption(v)
    assert cap.splitlines()[0] == "Why do fingers wrinkle?"
    assert "Z-Anatomy" in cap and "http" not in cap and "#shorts" not in cap.lower() and "Long YouTube" not in cap
    assert cap.splitlines()[-1] == "#skin #science #body #water #hands"


def test_post_sets_the_topic_cover_as_the_thumbnail(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x"); c = tmp_path / "cover.png"; c.write_bytes(b"png")
    monkeypatch.setenv("FB_PAGE_ID", "P"); monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T")
    monkeypatch.setattr(facebook, "_post", lambda path, tok, data: {"video_id": "V"} if data.get("upload_phase") == "start" else {"success": True})
    monkeypatch.setattr(facebook, "_upload", lambda *a: None)
    monkeypatch.setattr(facebook, "wait_uploaded", lambda *a: {})
    got = []
    monkeypatch.setattr(facebook, "set_cover", lambda vid, tok, img: got.append((vid, img.name)))
    assert facebook.post(f, "cap", ai=False, cover=c)["cover"] == "set" and got == [("V", "cover.png")]
    def refuse(*a):
        raise facebook.FacebookError("100: no")
    monkeypatch.setattr(facebook, "set_cover", refuse)
    assert facebook.post(f, "cap", ai=False, cover=c)["cover"].startswith("not set")


def test_new_shorts_go_with_youtube_and_old_ones_stay_in_the_backlog(monkeypatch, tmp_path):
    now = datetime(2026, 12, 18, 19, 30, tzinfo=timezone.utc)
    vids = []
    for name, at in [("crust", now - timedelta(minutes=30)), ("burp", now + timedelta(hours=17)),
                     ("old", now - timedelta(days=2))]:
        d = tmp_path / name; d.mkdir()
        v = FakeVideo(d, {"publish.json": {"youtube_id": "Y", "publish_at": at.isoformat()}}); v.id = name
        vids.append(v)
    monkeypatch.setattr("channelkit.video.all_videos", lambda: vids)
    posted = []
    monkeypatch.setattr(publish, "facebook_publish", lambda v, live=False: posted.append(v.id) or {"uploaded": True})
    publish.facebook_backfill(live=True, fresh=True, now=now, restore=lambda v: tmp_path / "f.mp4")
    assert posted == ["crust", "burp"]
    posted.clear()
    publish.facebook_backfill(live=True, limit=1, now=now, restore=lambda v: tmp_path / "f.mp4")
    assert posted == ["old"]
