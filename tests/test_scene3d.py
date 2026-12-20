import json

import pytest

from channelkit import config, runpod, scene3d, mascot_ar
from channelkit.video import Video


@pytest.fixture(autouse=True)
def tmp_videos(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def beat3d(text="Every QR code has three squares.", **shot):
    return {"text": text, "scene": {"kind": "3d", "shot": {"kit": "street", "focus": "shop_window", "move": "glide_in", **shot}}}


def test_kits_and_moves_exist():
    assert {"street", "desk"} <= scene3d.KITS
    assert "glide_in" in scene3d.MOVES


def test_shots_only_for_3d_beats_with_seconds_from_words():
    v = Video.new("QR", kind="short")
    v.write("script.json", {"beats": [{"text": "a photo beat", "scene": {"kind": "photo"}}, beat3d()]})
    s = scene3d.shots(v)
    assert [x["beat"] for x in s] == [1] and s[0]["name"] == "b01"
    assert 2.0 < s[0]["shot"]["seconds"] < 4.0   # 6 words at 150 wpm + slack
    assert s[0]["shot"]["quality"]["device"] == "OPTIX"   # runpod backend renders on the GPU


def test_unknown_kit_or_move_is_refused():
    v = Video.new("QR", kind="short")
    v.write("script.json", {"beats": [beat3d(kit="moon")]})
    with pytest.raises(ValueError, match="unknown kit"):
        scene3d.shots(v)
    v.write("script.json", {"beats": [beat3d(move="spin")]})
    with pytest.raises(ValueError, match="unknown move"):
        scene3d.shots(v)


def test_write_jobs(tmp_path):
    v = Video.new("QR", kind="short")
    v.write("script.json", {"beats": [beat3d()]})
    root = scene3d.write_jobs(v)
    job = json.loads((root / "jobs" / "b00.json").read_text())
    assert job["kit"] == "street" and job["focus"] == "shop_window"


def test_pod_body_carries_the_worker_and_no_api_key(monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "secret-key-123")
    body = runpod.pod_body("tok")
    assert body["gpu"]["id"] == "NVIDIA GeForce RTX 4090" and body["ports"] == ["8000/http"]
    assert json.loads(body["args"])["entrypoint"] == ["bash", "-c"]
    assert runpod.gpus()[0] == "NVIDIA GeForce RTX 4090"
    assert body["env"]["JOB_TOKEN"] == "tok" and body["env"]["WORKER_B64"]
    assert "secret-key-123" not in json.dumps(body)


def test_gpu_cap_refuses_when_month_is_spent():
    o = {**runpod.opts(), "monthly_usd_cap": 1.0, "usd_per_hour": 0.34, "max_minutes_per_job": 60}
    assert runpod.allow(o)[0]
    runpod.record("x", 120, o)   # 0.68 USD
    ok, why = runpod.allow(o)
    assert not ok and "cap" in why
    assert runpod.month_usd() == pytest.approx(0.68)


def test_package_holds_the_engine_and_jobs():
    import io, tarfile
    v = Video.new("QR", kind="short")
    v.write("script.json", {"beats": [beat3d()]})
    names = tarfile.open(fileobj=io.BytesIO(runpod.package(v)), mode="r:gz").getnames()
    assert "jobs/b00.json" in names and "blender/render_shot.py" in names and "blender/kits/street.py" in names


def test_clip_for(tmp_path):
    v = Video.new("QR", kind="short")
    assert scene3d.clip_for(v, 0) is None
    p = v.dir / "render" / "3d" / "b00"; p.mkdir(parents=True); (p / "clip.mp4").write_bytes(b"x")
    assert scene3d.clip_for(v, 0) == p / "clip.mp4"
