import shutil
import subprocess

import pytest

from channelkit import config, footage, render
from channelkit.video import Video

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def _clip(path, pattern="1,0,1,0,1"):
    """A landscape test clip: 1 s of tone (1) or silence (0) per digit."""
    parts = pattern.split(",")
    expr = "+".join(f"between(t,{i},{i + 1})" for i, p in enumerate(parts) if p == "1")
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={len(parts)}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={len(parts)}",
                    "-af", f"volume='if({expr},1,0)':eval=frame", "-shortest", "-c:v", "libx264", "-c:a", "aac",
                    str(path)], capture_output=True, check=True)
    return path


@pytest.fixture
def v(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    vid = Video.new("Unboxing the new camera", kind="short")
    (vid.dir / "footage").mkdir()
    _clip(vid.dir / "footage" / "a.mp4")
    return vid


def test_plan_takes_the_pauses_out(v):
    edit = footage.plan(v)
    assert len(edit["cuts"]) == 3 and all(c["src"] == "footage/a.mp4" for c in edit["cuts"])
    assert sum(c["end"] - c["start"] for c in edit["cuts"]) < 4.5


def test_check_flags_cuts_outside_the_clip_and_the_length(v, monkeypatch):
    v.write("edit.json", {"cuts": [{"src": "footage/a.mp4", "start": 2, "end": 99}, {"src": "footage/x.mp4", "start": 0, "end": 1}]})
    d = footage.check(v)["detail"]
    assert "cut 0: 2.0-99.0 s is outside" in d and "cut 1: 'footage/x.mp4' is missing" in d
    v.write("edit.json", {"cuts": [{"src": "footage/a.mp4", "start": 0, "end": 4}]})
    monkeypatch.setattr(footage, "_limits", lambda kind: (30.0, 45.0))
    assert "runs 4.0 s (need 30-45 s" in footage.check(v)["detail"]
    monkeypatch.setattr(footage, "_limits", lambda kind: (2.0, 45.0))
    assert footage.check(v)["ok"]


def test_make_renders_a_vertical_short_with_sound(v, monkeypatch):
    monkeypatch.setattr(footage, "_limits", lambda kind: (1.0, 60.0))
    footage.plan(v)
    e = v.read("edit.json"); e["cuts"][0]["text"] = "Look at this"; v.write("edit.json", e)
    out = footage.make(v)
    info = footage._probe(out)
    vid = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    assert (vid["width"], vid["height"]) == render.SIZES["short"] and footage.has_audio(out)
    assert 2 < footage.duration(out) < 5


def test_qa_swaps_length_for_the_footage_check_only_in_that_mode(v, monkeypatch):
    from channelkit import modes, policy
    names = lambda: [c["name"] for c in policy.qa(v)["checks"]]  # noqa: E731
    assert "length" in names() and footage.NAME not in names()
    monkeypatch.setattr(modes, "current", lambda cfg=None: "footage_edit")
    assert "length" not in names() and footage.NAME in names()
