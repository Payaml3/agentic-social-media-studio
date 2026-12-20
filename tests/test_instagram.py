"""Instagram Reels: request shapes, the YouTube slot, the AI label, hand-posted Reels and the backlog, offline."""
from datetime import datetime, timedelta, timezone

import pytest

from channelkit import facebook, instagram, policy, publish
from tests.test_facebook import FakeVideo

NOW = datetime(2026, 12, 18, 13, 4, tzinfo=timezone.utc)


def _ready(monkeypatch, tmp_path, files):
    v = FakeVideo(tmp_path, files)
    (v.dir / "render" / "short-instagram.mp4").write_bytes(b"x")
    monkeypatch.setattr(policy, "publish_decision", lambda v: (True, "QA passed"))
    monkeypatch.setattr(policy, "disclosure_needed", lambda v: True)
    monkeypatch.setattr(publish, "instagram_skip_list", lambda: set())
    return v


def _connect(monkeypatch, media=()):
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("IG_USER_ID", "IG")
    monkeypatch.setattr(instagram, "recent_media", lambda tok, ig: list(media))


def test_container_is_a_resumable_reel_with_the_ai_label():
    p = instagram.container_params("cap", True)
    assert p == {"media_type": "REELS", "upload_type": "resumable", "caption": "cap", "share_to_feed": True,
                 "thumb_offset": 0, "is_ai_generated": True}


def test_post_runs_container_upload_wait_publish(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("IG_USER_ID", "IG")
    calls = []
    def post(path, token, data):
        calls.append((path, data))
        return {"id": "C"} if path.endswith("/media") else {"id": "M"}
    monkeypatch.setattr(instagram, "_post", post)
    monkeypatch.setattr(instagram, "_upload", lambda c, t, p: calls.append(("upload", c)))
    monkeypatch.setattr(instagram, "wait_finished", lambda c, t, sleep=None: calls.append(("wait", c)) or "FINISHED")
    monkeypatch.setattr(instagram, "_get", lambda path, tok, params=None: {"permalink": "https://instagram.com/reel/x"})
    out = instagram.post(f, "caption", ai=True)
    assert [c[0] for c in calls] == ["/IG/media", "upload", "wait", "/IG/media_publish"]
    assert calls[0][1]["is_ai_generated"] is True and calls[3][1] == {"creation_id": "C"}
    assert out["media_id"] == "M" and out["permalink"].endswith("/x") and out["ai_label"] == "is_ai_generated"


def test_ai_label_moves_to_the_caption_if_the_api_refuses_the_field(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("IG_USER_ID", "IG")
    sent = []
    def post(path, token, data):
        if path.endswith("/media") and "is_ai_generated" in data:
            raise facebook.FacebookError("100: (#100) The parameter is_ai_generated is not supported")
        sent.append(data)
        return {"id": "C"} if path.endswith("/media") else {"id": "M"}
    monkeypatch.setattr(instagram, "_post", post)
    monkeypatch.setattr(instagram, "_upload", lambda *a: None)
    monkeypatch.setattr(instagram, "wait_finished", lambda *a, **k: "FINISHED")
    monkeypatch.setattr(instagram, "_get", lambda *a, **k: {})
    out = instagram.post(f, "cap", ai=True)
    assert sent[0]["caption"].endswith("Made with AI.") and out["ai_label"] == "caption"


def test_wait_finished_stops_on_error(monkeypatch):
    monkeypatch.setattr(instagram, "_get", lambda *a, **k: {"status_code": "ERROR", "status": "bad codec"})
    with pytest.raises(instagram.InstagramError, match="bad codec"):
        instagram.wait_finished("C", "T", sleep=lambda s: None)


def test_account_id_comes_from_the_page(monkeypatch):
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("FB_PAGE_ID", "P")
    monkeypatch.delenv("IG_USER_ID", raising=False)
    monkeypatch.setattr(instagram, "_get", lambda path, tok, params=None: {"instagram_business_account": {"id": "IG9"}})
    assert instagram.credentials()["IG_USER_ID"] == "IG9"


def test_waits_for_the_youtube_slot(monkeypatch, tmp_path):
    at = NOW + timedelta(hours=2)
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"},
                                       "publish.json": {"youtube_id": "Y", "publish_at": at.isoformat()}})
    monkeypatch.setattr(instagram, "post", lambda *a, **k: pytest.fail("posted before the slot"))
    assert publish.instagram_publish(v, live=True, now=NOW)["waiting"]


def test_posts_once_the_slot_has_come_and_records_it(monkeypatch, tmp_path):
    _connect(monkeypatch)
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "Wrinkly fingers #science"},
                                       "publish.json": {"youtube_id": "Y", "publish_at": (NOW - timedelta(minutes=4)).isoformat()}})
    got = {}
    monkeypatch.setattr(instagram, "post", lambda path, cap, ai: got.update(cap=cap, ai=ai) or {"media_id": "M", "permalink": "L"})
    r = publish.instagram_publish(v, live=True, now=NOW)
    assert r["uploaded"] and got["ai"] is True and got["cap"].startswith("Why do your fingers wrinkle in water?")
    assert v.read("instagram.json")["media_id"] == "M"


def test_not_connected_is_a_no_op(monkeypatch, tmp_path):
    for k in ("FB_PAGE_ACCESS_TOKEN", "IG_USER_ID", "FB_PAGE_ID"):
        monkeypatch.delenv(k, raising=False)
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}, "publish.json": {"youtube_id": "Y"}})
    r = publish.instagram_publish(v, live=True, now=NOW)
    assert r.get("not_connected") and not (tmp_path / "instagram.json").exists()


def test_a_reel_posted_by_hand_with_its_own_caption_is_recognised(monkeypatch, tmp_path):
    _connect(monkeypatch, [("M7", "why do your fingers wrinkle in water?? 🤯 follow for more", "L7")])
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "Something else entirely"},
                                       "publish.json": {"youtube_id": "Y"}})
    monkeypatch.setattr(instagram, "post", lambda *a, **k: pytest.fail("posted twice"))
    dry = publish.instagram_publish(v, live=False, now=NOW)
    assert dry["already_uploaded"] and dry["media_id"] == "M7" and not (tmp_path / "instagram.json").exists()
    r = publish.instagram_publish(v, live=True, now=NOW)
    assert r["already_uploaded"] and v.read("instagram.json")["media_id"] == "M7"


def test_the_skip_list_is_honoured(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"package.json": {"description": "cap"}, "publish.json": {"youtube_id": "Y"}})
    monkeypatch.setattr(publish, "instagram_skip_list", lambda: {v.id})
    monkeypatch.setattr(instagram, "post", lambda *a, **k: pytest.fail("posted a hand-posted Short"))
    assert publish.instagram_publish(v, live=True, now=NOW)["already_uploaded"]
    assert "posted by hand" in v.read("instagram.json")["skipped"]


def test_slot_run_takes_fresh_shorts_and_backfill_takes_old_ones_one_at_a_time(monkeypatch, tmp_path):
    vids = []
    for name, at in [("fresh", NOW - timedelta(minutes=4)), ("later", NOW + timedelta(hours=5)),
                     ("old1", NOW - timedelta(days=3)), ("old2", NOW - timedelta(days=5))]:
        d = tmp_path / name; d.mkdir()
        v = FakeVideo(d, {"publish.json": {"youtube_id": "Y", "publish_at": at.isoformat()}}); v.id = name
        vids.append(v)
    monkeypatch.setattr("channelkit.video.all_videos", lambda: vids)
    posted = []
    monkeypatch.setattr(publish, "instagram_publish", lambda v, live=False, now=None: posted.append(v.id) or {"uploaded": True})
    publish.instagram_run(live=True, now=NOW, restore=lambda v: tmp_path / "f.mp4")
    assert posted == ["fresh"]
    posted.clear()
    publish.instagram_run(live=True, backfill=True, limit=1, now=NOW, restore=lambda v: tmp_path / "f.mp4")
    assert posted == ["old2"]


def test_a_spurious_upload_400_is_retried_into_the_same_container(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x")
    sends = []
    def upload(c, t, p):
        sends.append(c)
        if len(sends) == 1:
            raise facebook.FacebookError("HTTP 400: {'debug_info': {'type': 'ProcessingFailedError'}}")
    monkeypatch.setattr(instagram, "_upload", upload)
    instagram.upload_into("C", "T", f)
    assert sends == ["C", "C"]
    sends.clear()
    monkeypatch.setattr(instagram, "_upload", lambda c, t, p: (_ for _ in ()).throw(facebook.FacebookError("190: bad token")))
    with pytest.raises(facebook.FacebookError, match="bad token"):
        instagram.upload_into("C", "T", f)
