import shutil

import pytest
from PIL import Image

from channelkit import config, motion2d, render
from channelkit.video import Video


@pytest.fixture
def v(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    vid = Video.new("What happens when a payout times out?", kind="short")
    (vid.dir / "assets").mkdir()
    Image.new("RGB", (1600, 900), "#334455").save(vid.dir / "assets" / "console.png")
    vid.write("script.json", {"beats": [
        {"text": "Your payout just timed out.", "scene": {"kind": "card", "text": "Your payout timed out", "accent": ["timed", "out"]}},
        {"text": "Here is what happens next.", "scene": {"kind": "flow", "steps": ["Request", "Bank", "Timeout", "Retry"], "active": 2}},
        {"text": "The retry queue picks it up.", "scene": {"kind": "screen", "img": "assets/console.png", "caption": "The retry queue"}},
    ]})
    return vid


def test_check_passes_good_scenes_and_names_bad_ones(v):
    assert motion2d.check(v)["ok"]
    s = v.read("script.json")
    s["beats"][1]["scene"]["active"] = 9
    s["beats"][2]["scene"]["img"] = "assets/missing.png"
    s["beats"][0]["scene"] = {"kind": "hologram"}
    v.write("script.json", s)
    d = motion2d.check(v)["detail"]
    assert "beat 0: scene kind" in d and "beat 1: flow active=9" in d and "beat 2: screen image" in d


def test_draw_makes_one_frame_per_beat_at_the_right_size(v):
    pngs = motion2d.draw(v)
    assert len(pngs) == 3 and all(Image.open(p).size == render.SIZES["short"] for p in pngs)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_make_renders_a_short(v):
    out = motion2d.make(v)
    assert out.exists() and out.stat().st_size > 10_000 and 2 < render.probe_seconds(out) < 15


def test_qa_adds_the_2d_check_only_in_motion2d_mode(v, monkeypatch):
    from channelkit import modes, policy
    names = lambda: [c["name"] for c in policy.qa(v)["checks"]]  # noqa: E731
    assert "2D scenes (motion2d)" not in names()
    monkeypatch.setattr(modes, "current", lambda cfg=None: "motion2d")
    assert "2D scenes (motion2d)" in names()
