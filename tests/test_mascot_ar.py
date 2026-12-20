import json
import shutil
import wave

import numpy as np
import pytest

from channelkit import config, mascot_ar
from channelkit.video import Video

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def _speech(path, spans, total, sr=mascot_ar.SR):
    """Noise bursts standing in for spoken phrases, silence between them."""
    a = np.zeros(int(total * sr))
    rng = np.random.default_rng(1)
    for s, e in spans:
        a[int(s * sr):int(e * sr)] = 0.3 * rng.standard_normal(int(e * sr) - int(s * sr))
    with wave.open(str(path), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def test_word_timing_snaps_beats_to_pauses(tmp_path):
    spans = [(0.1, 1.6), (2.2, 3.0), (3.6, 5.8)]
    _speech(tmp_path / "v.wav", spans, 6.2)
    audio = mascot_ar.load_mono(tmp_path / "v.wav")
    words, first = mascot_ar.word_timing(["You have seen this hole up close.", "But why?", "Engineers put it there on purpose, every time."], audio)
    assert len(words) == 17
    starts = [words[i]["startMs"] / 1000 for i in first]
    for got, (want, _) in zip(starts, spans):
        assert abs(got - want) < 0.15
    assert all(w["endMs"] >= w["startMs"] for w in words)


def test_build_writes_props_and_mix(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(mascot_ar, "RENDERER", tmp_path / "renderer")
    v = Video.new("AR test", kind="short")
    _speech(v.dir / "narration.wav", [(0.1, 1.2), (1.8, 3.0)], 3.3)
    (v.dir / "assets").mkdir()
    from PIL import Image
    Image.new("RGB", (90, 160), "skyblue").save(v.dir / "assets" / "r0.png")
    v.write("script.json", {"beats": [
        {"text": "This is the hole.", "scene": {"kind": "photo", "img": "assets/r0.png", "marker": {"x": 0.5, "y": 0.7, "label": "THIS"}}},
        {"text": "Here's why.", "scene": {"kind": "slam", "slam": {"text": "WHY?"}, "sfx": [{"kind": "ding", "offset": 0.2}]}}]})
    props = json.loads(mascot_ar.build(v).read_text())
    assert [s["kind"] for s in props["scenes"]] == ["photo", "slam", "end"]
    assert props["scenes"][1]["at"] == pytest.approx(1.8, abs=0.15)
    assert props["scenes"][0]["img"].endswith("assets/r0.png")
    assert props["duration"] == pytest.approx(3.3 + mascot_ar.END_CARD_SECONDS, abs=0.05)
    assert len(props["amp"]) >= 90 and set(props["poses"]) >= {"pose0", "pose1", "pose2"}
    pub = tmp_path / "renderer" / "public" / v.id
    assert (pub / "mix.wav").stat().st_size > 100_000 and (pub / "pose1.png").exists()


def test_build_needs_a_scene_on_every_beat(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    v = Video.new("No scenes", kind="short")
    v.write("script.json", {"beats": [{"text": "Hello."}]})
    with pytest.raises(ValueError):
        mascot_ar.build(v)


def test_style_check_blocks_weak_ar_shorts(tmp_path, monkeypatch):
    from channelkit import policy
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    v = Video.new("Weak short", kind="short")
    v.write("idea.json", {"hooks": [{"hook": "So, planes.", "score": 40}], "chosen_hook": "So, planes."})
    v.write("script.json", {"beats": [{"text": "So, planes have windows and the windows are made of acrylic and some other things too.", "scene": {"kind": "slam", "slam": {"text": "PLANES"}}}]})
    res = policy.check_style(v)
    assert not res["ok"]
    assert "hook score 40" in res["detail"] and "first frame" in res["detail"] and "beats [0]" in res["detail"]
    v.write("idea.json", {"hooks": [{"hook": "This hole is in every plane window.", "score": 70}], "chosen_hook": "This hole is in every plane window."})
    v.write("script.json", {"beats": [{"text": "This hole is in every plane window.", "scene": {"kind": "photo", "img": "assets/r0.png", "marker": {"x": 0.5, "y": 0.7, "label": "THIS HOLE"}}}]})
    assert policy.check_style(v)["ok"]


def test_fetch_photo_crops_to_vertical_and_records_free_asset(tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from channelkit import stock
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    buf = BytesIO(); Image.new("RGB", (1600, 900), "white").save(buf, "JPEG")
    class R:
        content = buf.getvalue()
        def raise_for_status(self): pass
    monkeypatch.setattr(stock.requests, "get", lambda *a, **k: R())
    v = Video.new("Photo test", kind="short")
    e = stock.fetch_photo(v, {"source": "pixabay", "url": "https://x/y.jpg", "page": "https://pixabay.com/p", "credit": "someone"}, "s0", "plane window")
    w, h = Image.open(v.dir / "assets" / "s0.jpg").size
    assert abs(w / h - 9 / 16) < 0.01 and e["realistic"] is False and e["credits"] == 0
    assert v.read("assets.json")[0]["file"] == "assets/s0.jpg"
