"""The comment-reply agent: what it answers, what it holds, and what it refuses to post (the founder 2026-12-17)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from channelkit import comments, config

OWN = "UCown"


@pytest.fixture(autouse=True)
def brand(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "kill_switch_file", lambda: tmp_path / "KILL_SWITCH")
    monkeypatch.setattr(config, "load", lambda path=None: {"channel": {"youtube_channel_id": OWN},
                                                           "comments": {"daily_quota": 2000,
                                                                        "platforms": ["youtube"]}})
    return tmp_path


def thread(cid, text, author="UCviewer", replies=(), age_days=1, video="vid1", likes=0):
    when = (datetime.now(timezone.utc) - timedelta(days=age_days)).isoformat().replace("+00:00", "Z")
    return {"snippet": {"videoId": video, "topLevelComment": {"id": cid, "snippet": {
        "authorChannelId": {"value": author}, "textOriginal": text, "publishedAt": when, "likeCount": likes,
        "authorDisplayName": "viewer"}}},
        "replies": {"comments": [{"snippet": {"authorChannelId": {"value": a}}} for a in replies]}}


class _Req:
    def __init__(self, value, log=None, call=None):
        self.value, self.log, self.call = value, log, call

    def execute(self):
        if self.log is not None:
            self.log.append(self.call)
        return self.value


class FakeYT:
    def __init__(self, threads):
        self.threads, self.calls = threads, []

    def commentThreads(self):
        return self

    def videos(self):
        return self

    def comments(self):
        return self

    def list(self, **kw):
        if "allThreadsRelatedToChannelId" in kw:
            return _Req({"items": self.threads})
        return _Req({"items": [{"id": "vid1", "snippet": {"title": "Why Farts Smell"}}]})

    def setModerationStatus(self, **kw):
        return _Req({}, self.calls, ("hold", kw["id"]))

    def insert(self, **kw):
        return _Req({}, self.calls, ("reply", kw["body"]["snippet"]["parentId"], kw["body"]["snippet"]["textOriginal"]))


def test_classify():
    assert comments.classify("why does it smell like eggs though") == "ok"
    assert comments.classify("check out my channel for more!!") == "spam"
    assert comments.classify("free crypto at www.scam.xyz") == "spam"
    assert comments.classify("kys") == "abuse"


def test_candidates_skip_own_answered_old_and_handled():
    st = {"handled": {"c5": {}}, "recent_replies": [], "quota": {}}
    threads = [thread("c1", "cool"), thread("c2", "mine", author=OWN), thread("c3", "answered", replies=[OWN]),
               thread("c4", "old", age_days=30), thread("c5", "done")]
    assert [c["id"] for c in comments.candidates(threads, OWN, st, 14)] == ["c1"]


def test_check_reply():
    assert comments.check_reply("Eggs, basically. Sulfur does the heavy lifting.", []) is None
    assert "uses" in comments.check_reply("Great question! Subscribe for more", [])
    assert comments.check_reply("see https://x.com", []) is not None
    assert comments.check_reply("x" * 300, []) is not None
    assert comments.check_reply("@bob yes", []) is not None
    assert comments.check_reply("Sulfur does the heavy lifting, basically eggs.",
                                ["Eggs, basically. Sulfur does the heavy lifting."]) == "too close to a recent reply"


def test_fetch_holds_spam_and_writes_inbox(brand):
    yt = FakeYT([thread("c1", "why eggs?", likes=3), thread("c2", "sub4sub anyone"), thread("c3", "kys")])
    res = comments.fetch(yt, live=True)
    assert res == {"to_answer": 1, "held": 1, "skipped": 1, "quota_left": 2000 - 1 - 50 - 1}
    assert ("hold", "c2") in yt.calls
    inbox = json.loads((brand / "comments" / "inbox.json").read_text())
    assert [c["id"] for c in inbox["comments"]] == ["c1"] and inbox["comments"][0]["video_title"] == "Why Farts Smell"
    st = json.loads((brand / "comments" / "state.json").read_text())
    assert st["handled"]["c2"]["action"] == "held" and st["handled"]["c3"]["action"] == "skipped"


def test_post_sends_passing_replies_and_lists_hearts(brand):
    yt = FakeYT([thread("c1", "why eggs?"), thread("c2", "lol"), thread("c3", "how?")])
    comments.fetch(yt, live=True)
    (brand / "comments" / "replies.json").write_text(json.dumps([
        {"id": "c1", "reply": "Sulfur. Your gut bacteria make it from the eggs you ate."},
        {"id": "c2", "skip": "low effort"},
        {"id": "c3", "reply": "Smash that like and find out"},
        {"id": "nope", "reply": "not in inbox"}]))
    res = comments.post(yt, live=True)
    assert [p["id"] for p in res["posted"]] == ["c1"]
    assert {r["id"] for r in res["refused"]} == {"c3", "nope"}
    assert res["skipped"] == [{"id": "c2", "why": "low effort"}]
    assert ("reply", "c1", "Sulfur. Your gut bacteria make it from the eggs you ate.") in yt.calls
    st = json.loads((brand / "comments" / "state.json").read_text())
    assert st["handled"]["c1"]["action"] == "replied" and st["handled"]["c2"]["action"] == "skipped"
    assert "c3" not in st["handled"]   # a refused reply is retried next run
    assert "lc=c1" in (brand / "comments" / "to-heart.md").read_text()


def test_kill_switch_stops_posting(brand):
    (brand / "KILL_SWITCH").write_text("stop")
    assert comments.post(FakeYT([]), live=True) == {"skipped": "kill switch is on"}


def test_auth_asks_for_reply_scope():
    from channelkit import youtube_auth
    assert comments.REPLY_SCOPE in youtube_auth.ALL_SCOPES


# Facebook and Instagram (the founder 2026-12-18)

from channelkit import meta_comments  # noqa: E402

PAGE, IG = "page1", "ig1"


def _when(days=1):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class FakeMeta:
    def __init__(self, scopes=("pages_read_engagement", "pages_manage_engagement", "instagram_basic",
                               "instagram_manage_comments")):
        self.scopes, self.posts = list(scopes), []

    def get(self, path, tok, q):
        if path == "/debug_token":
            return {"data": {"scopes": self.scopes}}
        if path == f"/{PAGE}/video_reels":
            return {"data": [{"id": "reel1", "description": "Why do farts smell?\n#science"}]}
        if path == "/reel1/comments":
            return {"data": [
                {"id": "r1_a", "message": "so it's sulfur?", "from": {"id": "u1", "name": "Ana"}, "created_time": _when()},
                {"id": "r1_b", "message": "mine", "from": {"id": PAGE}, "created_time": _when()},
                {"id": "r1_c", "message": "answered", "created_time": _when(),
                 "comments": {"data": [{"from": {"id": PAGE}}]}},
                {"id": "r1_d", "message": "old", "created_time": _when(30)},
                {"id": "r1_e", "message": "dm me on telegram for crypto", "created_time": _when()}]}
        if path == f"/{IG}":
            return {"username": "mybrand"}
        if path == f"/{IG}/media":
            return {"data": [{"id": "m1", "caption": "Why do fingers wrinkle?"}]}
        if path == "/m1/comments":
            return {"data": [
                {"id": "i1", "text": "wait, nerves do that??", "username": "bo", "timestamp": _when()},
                {"id": "i2", "text": "already", "username": "cy", "timestamp": _when(),
                 "replies": {"data": [{"username": "mybrand"}]}},
                {"id": "i3", "text": "kys", "username": "dd", "timestamp": _when()}]}
        raise AssertionError(path)

    def post(self, path, tok, data):
        self.posts.append((path, data))
        return {"id": "new"}


@pytest.fixture
def meta(monkeypatch):
    fake = FakeMeta()
    monkeypatch.setattr(meta_comments, "_http", lambda: (fake.get, fake.post))
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "tok"); monkeypatch.setenv("FB_PAGE_ID", PAGE)
    monkeypatch.setenv("IG_USER_ID", IG)
    monkeypatch.setattr(config, "brand", lambda: "test-brand")
    monkeypatch.setattr(config, "load", lambda path=None: {"channel": {}, "comments": {
        "platforms": ["facebook", "instagram"]}})
    return fake


def test_meta_fetch_triages_and_writes_inbox(brand, meta):
    res = comments.fetch(live=True)
    assert res["to_answer"] == 2 and res["held"] == 1 and res["skipped"] == 1 and "errors" not in res
    inbox = json.loads((brand / "comments" / "inbox.json").read_text())
    got = {c["id"]: c for c in inbox["comments"]}
    assert set(got) == {"fb:r1_a", "ig:i1"}
    assert got["fb:r1_a"]["platform"] == "facebook" and got["fb:r1_a"]["video_title"] == "Why do farts smell?"
    assert ("/r1_e", {"is_hidden": "true"}) in meta.posts      # spam hidden, not deleted
    st = json.loads((brand / "comments" / "state.json").read_text())
    assert st["handled"]["fb:r1_e"]["action"] == "held" and st["handled"]["ig:i3"]["action"] == "skipped"


def test_meta_post_replies_and_likes(brand, meta):
    comments.fetch(live=True)
    (brand / "comments" / "replies.json").write_text(json.dumps([
        {"id": "fb:r1_a", "reply": "Sulfur, yes. Your gut bacteria are tiny chemists."},
        {"id": "ig:i1", "reply": "Nerves, yes. Wrinkly fingers grip wet things better."}]))
    res = comments.post(live=True)
    assert {p["id"] for p in res["posted"]} == {"fb:r1_a", "ig:i1"} and not res["refused"]
    assert ("/r1_a/comments", {"message": "Sulfur, yes. Your gut bacteria are tiny chemists."}) in meta.posts
    assert ("/r1_a/likes", {}) in meta.posts
    assert ("/i1/replies", {"message": "Nerves, yes. Wrinkly fingers grip wet things better."}) in meta.posts
    st = json.loads((brand / "comments" / "state.json").read_text())
    assert st["handled"]["fb:r1_a"]["action"] == "replied" and st["handled"]["ig:i1"]["action"] == "replied"


def test_meta_missing_permission_is_named_and_others_run(brand, meta):
    meta.scopes = ["pages_read_engagement", "instagram_basic", "instagram_manage_comments"]
    res = comments.fetch(live=False)
    assert res["to_answer"] == 1
    assert res["errors"] == ["facebook: the Page token lacks pages_manage_engagement"]


def test_platform_ids():
    assert meta_comments.platform_of("fb:1_2") == "facebook" and meta_comments.raw_id("fb:1_2") == "1_2"
    assert meta_comments.platform_of("Ugx123") == "youtube" and meta_comments.raw_id("Ugx123") == "Ugx123"


def test_meta_other_error_names_the_platform(brand, meta, monkeypatch):
    def boom(path, tok, q):
        if path == "/debug_token":
            return {"data": {"scopes": meta.scopes}}
        if path.startswith(f"/{IG}"):
            raise RuntimeError("190: Invalid OAuth 2.0 Access Token")
        return meta.get(path, tok, q)
    monkeypatch.setattr(meta_comments, "_http", lambda: (boom, meta.post))
    res = comments.fetch(live=False)
    assert res["to_answer"] == 1 and res["errors"] == ["instagram: 190: Invalid OAuth 2.0 Access Token"]
