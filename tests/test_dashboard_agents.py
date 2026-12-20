import io
import json

from channelkit import dashboard


ROLES = [{"id": "scriptwriter", "title": "Scriptwriter"}, {"id": "packager", "title": "Packager"},
         {"id": "voice", "title": "Voice"}, {"id": "editor", "title": "Editor"}]


def test_agents_status_from_tickets_and_trays():
    videos = [{"stage": "rendered"}, {"stage": "rendered"}, {"stage": "awaiting_approval"}]
    tickets = {"scriptwriter": {"open": 1, "claimed": 1, "now": "Write the plane script"},
               "voice": {"open": 1, "blocked": 1}}
    by = {a["id"]: a for a in dashboard._agents(ROLES, videos, tickets)}
    assert by["scriptwriter"]["status"] == "working" and by["scriptwriter"]["now"] == "Write the plane script"
    assert by["voice"]["status"] == "blocked"
    assert by["packager"]["status"] == "queued" and by["packager"]["tray"] == 2
    assert by["editor"]["status"] == "idle"


def test_tickets_none_without_token(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert dashboard._tickets("https://github.com/o/r") is None


def test_tickets_counts_by_role(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "x")
    pages = {"open": [{"title": "Score hooks", "labels": [{"name": "ticket"}, {"name": "role:hook-scorer"}, {"name": "claimed"}]},
                      {"title": "PR", "pull_request": {}, "labels": [{"name": "role:hook-scorer"}]}],
             "closed": [{"title": "Old", "labels": [{"name": "ticket"}, {"name": "role:hook-scorer"}]}]}

    def fake(req, timeout=0):
        state = "open" if "state=open" in req.full_url else "closed"
        return io.BytesIO(json.dumps(pages[state]).encode())

    monkeypatch.setattr(dashboard.live.urllib.request, "urlopen", fake)
    t = dashboard._tickets("https://github.com/o/r")["hook-scorer"]
    assert t == {"open": 1, "claimed": 1, "blocked": 0, "done_7d": 1, "now": "Score hooks"}


def test_tickets_none_on_network_error(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "x")

    def boom(req, timeout=0):
        raise OSError("offline")

    monkeypatch.setattr(dashboard.live.urllib.request, "urlopen", boom)
    assert dashboard._tickets("https://github.com/o/r") is None


def test_live_answer_without_token():
    assert dashboard.live.answer("o/r", token="")["ok"] is False


def test_live_answer_shapes(monkeypatch):
    def fake(req, timeout=0):
        u = req.full_url
        assert req.get_method() == "GET"
        if "/pulls?state=open" in u:
            data = [{"number": 7, "title": "Script: fingers", "html_url": "h", "head": {"ref": "claude/x"}, "updated_at": "t"}]
        elif "/pulls?state=closed" in u:
            data = [{"number": 6, "title": "Merged one", "merged_at": "2026-12-10T00:00:00Z"}, {"number": 5, "title": "Closed"}]
        else:
            data = []
        return io.BytesIO(json.dumps(data).encode())

    monkeypatch.setattr(dashboard.live.urllib.request, "urlopen", fake)
    a = dashboard.live.answer("o/r", token="t")
    assert a["ok"] and a["open_prs"][0]["number"] == 7 and [p["number"] for p in a["merged"]] == [6]


def test_build_ships_live_function(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard, "_repo", lambda: "https://github.com/acme/chan")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    dashboard.build(tmp_path)
    src = (tmp_path / "api" / "live.py").read_text()
    assert 'REPO = "acme/chan"' in src and (tmp_path / "vercel.json").exists()


def test_channels_link_each_platform_page_and_dashboards(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard.config, "ROOT", tmp_path)
    v = tmp_path / "videos" / "b" / "v1"
    v.mkdir(parents=True)
    (v / "publish.json").write_text("{}")
    ch = {"handle": "@chan", "youtube_channel_id": "UC1", "socials": {"instagram": "@ig.x", "tiktok": "@tt.x", "facebook": ""}}
    out = {c["id"]: c for c in dashboard._channels(ch, {"platforms": ["youtube", "instagram", "facebook", "tiktok"]}, "b")}
    assert list(out) == ["youtube", "instagram", "facebook", "tiktok"]
    assert out["youtube"]["page"] == "https://www.youtube.com/@chan" and out["youtube"]["status"] == "posting"
    assert out["youtube"]["links"][0]["url"] == "https://studio.youtube.com/channel/UC1"
    assert out["instagram"]["page"] == "https://www.instagram.com/ig.x/" and out["instagram"]["status"] == "not connected yet"
    assert out["tiktok"]["page"] == "https://www.tiktok.com/@tt.x"
    assert out["facebook"]["page"] == "" and out["facebook"]["page_hint"].startswith("https://www.facebook.com/")
    assert all(l["url"].startswith("https://") for c in out.values() for l in c["links"])


def test_schedule_splits_aired_from_next(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone
    monkeypatch.setattr(dashboard.config, "ROOT", tmp_path)
    for vid, at in (("a", "2026-12-17T13:00:00+00:00"), ("b", "2026-12-19T13:00:00+00:00")):
        d = tmp_path / "videos" / "b" / vid
        d.mkdir(parents=True)
        (d / "video.json").write_text(json.dumps({"id": vid, "title": vid.upper(), "kind": "short", "stage": "scheduled"}))
        (d / "publish.json").write_text(json.dumps({"youtube_id": "Y" + vid, "publish_at": at}))
    (tmp_path / "videos" / "b" / "a" / "facebook.json").write_text(json.dumps({"video_id": "123"}))
    s = dashboard._schedule("b", now=datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert [x["id"] for x in s["aired"]] == ["a"] and [x["id"] for x in s["next"]] == ["b"]
    assert s["aired"][0]["posts"]["facebook"]["url"] == "https://www.facebook.com/reel/123"
    assert s["next"][0]["posts"]["youtube"]["url"] == "https://www.youtube.com/shorts/Yb"


def test_schedule_says_when_each_platform_gets_a_short(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone
    monkeypatch.setattr(dashboard.config, "ROOT", tmp_path)
    for vid, at in (("old", "2026-12-17T13:00:00+00:00"), ("now", "2026-12-18T19:00:00+00:00"),
                    ("hand", "2026-12-16T13:00:00+00:00")):
        d = tmp_path / "videos" / "b" / vid
        d.mkdir(parents=True)
        (d / "video.json").write_text(json.dumps({"id": vid, "title": vid, "kind": "short", "stage": "scheduled"}))
        (d / "publish.json").write_text(json.dumps({"youtube_id": "Y" + vid, "publish_at": at}))
    (tmp_path / "videos" / "b" / "hand" / "tiktok.json").write_text(json.dumps({"mode": "manual"}))
    (tmp_path / "videos" / "b" / "now" / "tiktok.json").write_text(json.dumps({"mode": "draft", "publish_id": "p"}))
    (tmp_path / "publish" / "tiktok" / "b").mkdir(parents=True)
    (tmp_path / "publish" / "tiktok" / "b" / "old.mp4").write_text("")
    s = dashboard._schedule("b", now=datetime(2026, 12, 18, 18, 45, tzinfo=timezone.utc),
                            pub_cfg={"stories": True, "instagram_skip": ["hand"]})
    by = {x["id"]: x for x in s["aired"] + s["next"]}
    assert by["hand"]["posts"]["tiktok"]["mode"] == "manual"                       # posted by hand, not missing
    assert by["old"]["pending"]["tiktok"]["note"] == "Draft queued"
    assert by["hand"]["pending"]["facebook"]["at"].startswith("2026-12-18T23:00")  # oldest slot, next backfill run
    assert by["old"]["pending"]["facebook"]["at"].startswith("2026-12-19T07:00")
    assert by["hand"]["pending"]["instagram"]["note"] == "Posted by hand"
    assert by["old"]["pending"]["instagram"]["note"] == "Backfill off"
    assert by["now"]["pending"]["instagram"] == {"note": "Reel + Story at the slot", "at": "2026-12-18T19:00:00+00:00"}


def test_a_platform_with_credentials_shows_connected_before_its_first_post(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard.config, "ROOT", tmp_path)
    monkeypatch.setenv("CK_CONNECTED", "instagram,facebook")
    out = {c["id"]: c for c in dashboard._channels({}, {"platforms": ["youtube", "instagram", "tiktok"]}, "b")}
    assert out["instagram"]["status"] == "connected" and out["tiktok"]["status"] == "not connected yet"
    assert out["facebook"]["status"] == "not planned"
