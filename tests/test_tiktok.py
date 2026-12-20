"""TikTok Content Posting API: request shapes, chunking and the refusal rules, without network."""
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from channelkit import tiktok

MB = 1024 * 1024


def test_auth_url_asks_only_for_the_three_scopes():
    q = parse_qs(urlparse(tiktok.auth_url("KEY", state="s")).query)
    assert q["client_key"] == ["KEY"] and q["response_type"] == ["code"]
    assert q["scope"] == ["user.info.basic,video.upload,video.publish"]
    assert q["redirect_uri"] == [tiktok.REDIRECT_URI]


@pytest.mark.parametrize("size,expect", [
    (3 * MB, (3 * MB, 1)),            # under 5 MB: one whole chunk
    (10 * MB, (10 * MB, 1)),
    (25 * MB, (10 * MB, 2)),          # remainder rides on the last chunk (15 MB)
    (48 * MB + 7, (10 * MB, 4)),
])
def test_chunk_plan(size, expect):
    chunk, count = tiktok.chunk_plan(size)
    assert (chunk, count) == expect
    last = size - chunk * (count - 1)
    assert last <= 128 * MB and (count == 1 or chunk >= 5 * MB)


def test_post_info_always_carries_the_ai_label():
    assert tiktok.post_info("t", "SELF_ONLY", True)["is_aigc"] is True


def test_post_refuses_privacy_the_account_does_not_offer(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x" * 10)
    monkeypatch.setattr(tiktok, "creator_info", lambda tok: {"privacy_level_options": ["SELF_ONLY"]})
    with pytest.raises(tiktok.TikTokError, match="not offered"):
        tiktok.post(f, "t", ai=True, privacy="PUBLIC_TO_EVERYONE", token="T")


def test_post_uploads_every_chunk_and_reports_status(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x" * (12 * MB))
    calls, puts = [], []
    def api(tok, path, body=None):
        calls.append((path, body))
        if path.endswith("/video/init/"):
            return {"publish_id": "p1", "upload_url": "https://up"}
        return {"status": "PUBLISH_COMPLETE"}
    monkeypatch.setattr(tiktok, "creator_info", lambda tok: {"privacy_level_options": ["SELF_ONLY"], "creator_username": "gb"})
    monkeypatch.setattr(tiktok, "_api", api)
    monkeypatch.setattr(tiktok, "_upload", lambda url, p, c, n: puts.append((url, c, n)))
    out = tiktok.post(f, "title", ai=True, token="T")
    init = calls[0][1]
    assert init["post_info"]["is_aigc"] is True and init["post_info"]["privacy_level"] == "SELF_ONLY"
    assert init["source_info"] == {"source": "FILE_UPLOAD", "video_size": 12 * MB, "chunk_size": 10 * MB, "total_chunk_count": 1}
    assert puts == [("https://up", 10 * MB, 1)]
    assert out["status"] == "PUBLISH_COMPLETE" and out["publish_id"] == "p1"


def test_missing_credentials_name_the_secrets(monkeypatch):
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
        monkeypatch.delenv("MY_BRAND_" + k, raising=False)
    with pytest.raises(tiktok.TikTokError, match="TIKTOK_REFRESH_TOKEN"):
        tiktok.credentials()


class _Resp:
    def __init__(self, code, data): self.status_code, self._d, self.text = code, data, str(data)
    def json(self): return self._d


def test_api_errors_are_raised_with_their_code():
    with pytest.raises(tiktok.TikTokError, match="unaudited_client_can_only_post_to_private_accounts"):
        tiktok._check(_Resp(403, {"error": {"code": "unaudited_client_can_only_post_to_private_accounts", "message": "m"}}))
    with pytest.raises(tiktok.TikTokError, match="invalid_grant"):
        tiktok._check(_Resp(400, {"error": "invalid_grant", "error_description": "expired"}))
    assert tiktok._check(_Resp(200, {"data": {"a": 1}, "error": {"code": "ok"}}))["data"] == {"a": 1}


def test_draft_goes_to_the_inbox_endpoint_without_post_info(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x" * 100)
    calls = []
    def api(tok, path, body=None):
        calls.append((path, body))
        if path.endswith("/init/"):
            return {"publish_id": "d1", "upload_url": "https://up"}
        return {"status": "SEND_TO_USER_INBOX"}
    monkeypatch.setattr(tiktok, "_api", api)
    monkeypatch.setattr(tiktok, "_upload", lambda *a: None)
    out = tiktok.draft(f, token="T")
    assert calls[0][0] == "/post/publish/inbox/video/init/" and "post_info" not in calls[0][1]
    assert out["status"] == "SEND_TO_USER_INBOX" and out["mode"] == "draft"


def test_rotated_refresh_token_is_written_for_the_workflow(monkeypatch, tmp_path):
    out = tmp_path / "rt"
    monkeypatch.setenv("TIKTOK_REFRESH_TOKEN_OUT", str(out))
    monkeypatch.setattr(tiktok, "credentials", lambda: {"TIKTOK_CLIENT_KEY": "k", "TIKTOK_CLIENT_SECRET": "s", "TIKTOK_REFRESH_TOKEN": "old"})
    monkeypatch.setattr(tiktok, "refresh", lambda k, s, r: {"access_token": "A", "refresh_token": "new"})
    assert tiktok.access_token() == "A"
    assert out.read_text() == "new"


def test_tiktok_publish_prefers_the_tiktok_cut(monkeypatch, tmp_path):
    from channelkit import config, policy, publish, tiktok
    from channelkit.video import Video

    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(policy, "kill_switch_on", lambda: False)
    v = Video.new("why do fingers wrinkle", kind="short")
    v.write("qa.json", {"passed": True})
    (v.dir / "render").mkdir(parents=True, exist_ok=True)
    (v.dir / "render" / "short.mp4").write_bytes(b"youtube")
    (v.dir / "render" / "short-tiktok.mp4").write_bytes(b"tiktok")
    sent = {}

    def fake_draft(media):
        sent["media"] = media.name
        return {"status": "SEND_TO_USER_INBOX", "publish_id": "p1", "fail_reason": ""}

    monkeypatch.setattr(tiktok, "draft", fake_draft)
    res = publish.tiktok_publish(v, live=True, draft=True)
    assert res["uploaded"] is True
    assert sent["media"] == "short-tiktok.mp4"
    assert (v.dir / "tiktok.json").exists()


def test_tiktok_caption_is_built_from_the_film_when_there_is_no_package(monkeypatch, tmp_path):
    from channelkit import config, publish
    from channelkit.video import Video

    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    v = Video.new("Why You Burp 🫧", kind="short")
    v.write("idea.json", {"subtopic": "human body", "angle": "You swallow air with food. It collects in the stomach."})
    v.write("script.json", {"hook": "Burps are mostly swallowed air. Before you blame the soda, stop. Why?"})
    (v.dir / "credits.txt").write_text("Anatomy: Z-Anatomy (CC BY-SA 4.0)\n")
    cap = publish.tiktok_caption(v)
    assert cap.startswith("Why You Burp 🫧\n\nBurps are mostly swallowed air. You swallow air with food.")
    assert "#humanbody" in cap and "#science" in cap
    assert cap.rstrip().endswith("Anatomy: Z-Anatomy (CC BY-SA 4.0)")
    assert publish.tiktok_post_info(v, True)["title"] == cap
