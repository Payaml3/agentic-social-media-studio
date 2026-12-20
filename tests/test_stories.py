"""Stories on Instagram and Facebook: request shapes, the slot, one Story per platform, the burned-in label, offline."""
from datetime import datetime, timedelta, timezone

from channelkit import facebook, instagram, policy, stories
from tests.test_facebook import FakeVideo

NOW = datetime(2026, 12, 18, 13, 4, tzinfo=timezone.utc)
SLOT = (NOW - timedelta(minutes=4)).isoformat()


def _ready(monkeypatch, tmp_path, files, ai=True):
    v = FakeVideo(tmp_path, files)
    (v.dir / "render" / "short-instagram.mp4").write_bytes(b"x")
    monkeypatch.setattr(policy, "publish_decision", lambda v: (True, "QA passed"))
    monkeypatch.setattr(policy, "disclosure_needed", lambda v: ai)
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("IG_USER_ID", "IG"); monkeypatch.setenv("FB_PAGE_ID", "P")
    return v


def _fake_make(calls):
    def make(src, out, ai):
        calls.append(("make", ai)); out.write_bytes(b"clip"); return out
    return make


def test_instagram_story_is_a_resumable_stories_container(monkeypatch, tmp_path):
    f = tmp_path / "s.mp4"; f.write_bytes(b"x")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("IG_USER_ID", "IG")
    calls = []
    monkeypatch.setattr(instagram, "_post", lambda p, t, d: calls.append((p, d)) or ({"id": "C"} if p.endswith("/media") else {"id": "M"}))
    monkeypatch.setattr(instagram, "_upload", lambda c, t, p: calls.append(("upload", c)))
    monkeypatch.setattr(instagram, "wait_finished", lambda c, t, sleep=None: "FINISHED")
    out = instagram.post_story(f)
    assert calls[0] == ("/IG/media", {"media_type": "STORIES", "upload_type": "resumable"})
    assert calls[-1] == ("/IG/media_publish", {"creation_id": "C"}) and out["media_id"] == "M"


def test_facebook_story_runs_start_upload_finish(monkeypatch, tmp_path):
    f = tmp_path / "s.mp4"; f.write_bytes(b"x")
    monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "T"); monkeypatch.setenv("FB_PAGE_ID", "P")
    calls = []
    def post(p, t, d):
        calls.append((p, d))
        return {"video_id": "V"} if d["upload_phase"] == "start" else {"success": True, "post_id": "PP"}
    monkeypatch.setattr(facebook, "_post", post)
    monkeypatch.setattr(facebook, "_upload", lambda v, t, p: calls.append(("upload", v)))
    monkeypatch.setattr(facebook, "wait_uploaded", lambda v, t, sleep=None: {})
    out = facebook.post_story(f)
    assert [c[0] for c in calls] == ["/P/video_stories", "upload", "/P/video_stories"]
    assert calls[2][1] == {"upload_phase": "finish", "video_id": "V"} and out == {"video_id": "V", "post_id": "PP"}


def test_story_waits_for_the_slot(monkeypatch, tmp_path):
    later = (NOW + timedelta(hours=1)).isoformat()
    v = _ready(monkeypatch, tmp_path, {"publish.json": {"publish_at": later}, "instagram.json": {"media_id": "M"}})
    assert stories.story_publish(v, live=True, now=NOW)["waiting"]


def test_story_goes_only_where_the_reel_is_up_and_once(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"publish.json": {"publish_at": SLOT}, "instagram.json": {"media_id": "M"}})
    calls = []
    monkeypatch.setattr(instagram, "post_story", lambda clip: calls.append("ig") or {"media_id": "S"})
    monkeypatch.setattr(facebook, "post_story", lambda clip: calls.append("fb") or {"video_id": "F"})
    out = stories.story_publish(v, live=True, now=NOW, make=_fake_make(calls))
    assert out["posted"] == ["instagram"] and calls == [("make", True), "ig"]
    assert v.read("stories.json")["instagram"]["ai_label"] == "burned in"
    # The Facebook Reel goes up later: the next run posts only the Facebook Story.
    v.write("facebook.json", {"video_id": "R"})
    calls.clear()
    out = stories.story_publish(v, live=True, now=NOW, make=_fake_make(calls))
    assert out["posted"] == ["facebook"] and calls[-1] == "fb"
    assert set(v.read("stories.json")) == {"instagram", "facebook"}
    assert stories.story_publish(v, live=True, now=NOW)["posted"] == []


def test_a_refused_story_is_reported_and_retried_next_run(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"publish.json": {"publish_at": SLOT}, "instagram.json": {"media_id": "M"},
                                       "facebook.json": {"video_id": "R"}})
    def refuse(clip):
        raise facebook.FacebookError("10: not an Instagram Business account")
    monkeypatch.setattr(instagram, "post_story", refuse)
    monkeypatch.setattr(facebook, "post_story", lambda clip: {"video_id": "F"})
    out = stories.story_publish(v, live=True, now=NOW, make=_fake_make([]))
    assert out["posted"] == ["facebook"] and "Business" in out["errors"]["instagram"]
    assert "instagram" not in v.read("stories.json")


def test_dry_run_sends_nothing(monkeypatch, tmp_path):
    v = _ready(monkeypatch, tmp_path, {"publish.json": {"publish_at": SLOT}, "instagram.json": {"media_id": "M"}}, ai=False)
    out = stories.story_publish(v, live=False, now=NOW, make=lambda *a: (_ for _ in ()).throw(AssertionError))
    assert out["dry_run"] and out["would_post"] == ["instagram"] and out["ai_label_burned_in"] is False


def test_label_layer_draws_the_ai_line_only_when_needed():
    with_ai = stories.label_layer((1080, 1920), True)
    without = stories.label_layer((1080, 1920), False)
    band = (0, int(1920 * 0.84), 1080, int(1920 * 0.9))
    assert with_ai.crop(band).getbbox() is not None and without.crop(band).getbbox() is None
    assert without.crop((0, int(1920 * 0.14), 1080, int(1920 * 0.25))).getbbox() is not None


def test_make_clip_cuts_the_hook_with_the_label(tmp_path):
    import shutil, subprocess
    import pytest
    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg")
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=1080x1920:d=20:r=10",
                    "-f", "lavfi", "-i", "sine=d=20", "-shortest", "-pix_fmt", "yuv420p", str(src)], check=True)
    out = stories.make_clip(src, tmp_path / "story.mp4", True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True, check=True).stdout)
    assert abs(dur - stories.STORY_S) < 0.6
