import shutil

import pytest

from channelkit import config, render
from channelkit.video import Video

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def test_render_short_from_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    v = Video.new("Test short", kind="short")
    v.write("script.json", {"beats": [{"text": "Wait, why does your phone die in the cold?", "card": "Why do phones die in the cold?", "accent": "cold?"},
                                      {"text": "Here's the weird part.", "card": "The weird part"}]})
    out = render.render(v)
    assert out.exists() and out.stat().st_size > 10_000
    assert 2 < render.probe_seconds(out) < 10
