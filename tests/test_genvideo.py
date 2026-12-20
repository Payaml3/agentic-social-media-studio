import io
import json
import tarfile

import pytest

from channelkit import genvideo, runpod
from channelkit.video import Video


def _video(tmp_path, monkeypatch, beats):
    v = Video.load("20261211-ai-gpu-test-rainy-street")
    monkeypatch.setattr(Video, "read", lambda self, name, default=None: {"beats": beats} if name == "script.json" else default)
    return v


def test_shots_only_for_gen_beats(tmp_path, monkeypatch):
    v = _video(tmp_path, monkeypatch, [
        {"text": "a", "scene": {"kind": "gen", "gen": {"image": "street", "motion": "dolly", "seconds": 3}}},
        {"text": "b", "scene": {"kind": "3d"}}])
    s = genvideo.shots(v)
    assert [x["name"] for x in s] == ["b00"] and s[0]["job"]["seconds"] == 3


def test_gen_beat_needs_both_prompts(tmp_path, monkeypatch):
    v = _video(tmp_path, monkeypatch, [{"text": "a", "scene": {"kind": "gen", "gen": {"image": "street"}}}])
    with pytest.raises(ValueError):
        genvideo.shots(v)


def test_package_brings_its_own_run_script():
    names = tarfile.open(fileobj=io.BytesIO(genvideo.package(Video.load("20261211-ai-gpu-test-rainy-street")))).getnames()
    assert "run.sh" in names and "genvideo/gen.py" in names and "jobs/b00.json" in names


def test_gen_pods_get_big_memory_gpu_and_disk_but_share_the_cap():
    o = runpod.opts("gen")
    assert o["disk"] >= 100 and "L40S" in o["gpu"] and o["monthly_usd_cap"] == runpod.opts()["monthly_usd_cap"]
    assert runpod.pod_body("tok", o)["disk"] == o["disk"]


def test_sweep_deletes_only_our_leftover_pods(monkeypatch):
    calls = []

    def api(method, path, body=None):
        calls.append((method, path))
        return [{"id": "a", "name": "odd-signal-3d-1"}, {"id": "b", "name": "someone-else"}] if method == "GET" else {}
    monkeypatch.setattr(runpod, "_api", api)
    assert runpod.sweep() == ["a"]
    assert ("DELETE", "/pods/a") in calls and ("DELETE", "/pods/b") not in calls


def test_ai_shots_always_get_the_ai_label():
    from channelkit import policy
    assert policy.ai_media(Video.load("20261211-ai-gpu-test-rainy-street"))["visuals"] is True


def test_inspector_self_test_beats_generate_nothing():
    s = genvideo.shots(Video.load("20261211-ai-inspector-test"))
    assert [x["job"].get("judge_file", "") != "" for x in s] == [True, True, False, False]
    assert s[2]["job"]["people"] is False and "parked cars stay still" in s[2]["job"]["moving"]


def test_qa_fails_an_ai_shot_that_neither_passed_nor_fell_back(tmp_path, monkeypatch):
    from channelkit import policy
    beats = [{"text": "a", "scene": {"kind": "gen", "gen": {"image": "x", "motion": "y"}}},
             {"text": "b", "scene": {"kind": "slam"}},
             {"text": "c", "scene": {"kind": "gen", "gen": {"image": "x", "motion": "y"}}}]
    v = _video(tmp_path, monkeypatch, beats)
    monkeypatch.setattr(Video, "dir", property(lambda self: tmp_path))
    for i, rep in ((0, {"passed": True, "fallback": False}), (2, {"passed": False, "fallback": True})):
        d = v.dir / "render" / "gen" / f"b{i:02d}"
        d.mkdir(parents=True)
        (d / "report.json").write_text(json.dumps(rep))
    assert policy.check_ai_shots(v)["ok"]
    (v.dir / "render" / "gen" / "b02" / "report.json").write_text(json.dumps({"passed": False, "fallback": False}))
    assert not policy.check_ai_shots(v)["ok"]
    (v.dir / "render" / "gen" / "b02" / "report.json").unlink()
    assert not policy.check_ai_shots(v)["ok"]


def test_ai_pods_keep_models_on_a_network_volume(monkeypatch):
    calls = []

    def api(method, path, body=None):
        calls.append((method, path, body))
        if path == "/network-volumes" and method == "GET":
            return []
        if path.startswith("/catalog/datacenters"):
            return {"dataCenters": [
                {"id": "EU-X", "gpuAvailability": [{"id": "NVIDIA A40", "availability": "HIGH"}]},
                {"id": "US-Y", "gpuAvailability": [{"id": "NVIDIA L40S", "availability": "MEDIUM"}]}]}
        if path == "/network-volumes":
            return {"id": "vol1", "dataCenterId": body["dataCenter"]}
        if path == "/pods":
            return {"id": "pod1"}
    monkeypatch.setattr(runpod, "_api", api)
    o = {**runpod.opts("gen"), "volume": {"name": "odd-signal-models", "size_gb": 120}}
    pod = runpod.create_pod("tok", o)
    made = [b for m, p, b in calls if p == "/network-volumes" and m == "POST"][0]
    assert made["dataCenter"] == "US-Y" and made["size"] == o["volume"]["size_gb"]   # the first GPU counts most
    body = [b for m, p, b in calls if p == "/pods"][0]
    assert body["cloud"] == "SECURE" and body["dataCenterIds"] == ["US-Y"]
    assert body["mounts"]["network"][0]["volumeId"] == "vol1" and body["env"]["HF_HOME"].startswith("/workspace")
    assert pod["_gpu"] == o["gpu"]


def test_existing_volume_is_reused_and_a_full_data_center_falls_back(monkeypatch):
    import urllib.error

    def api(method, path, body=None):
        if path == "/network-volumes":
            assert method == "GET"
            return [{"id": "vol1", "name": "odd-signal-models", "dataCenterId": "US-Y"}]
        if path == "/pods":
            if body.get("mounts"):
                raise urllib.error.HTTPError(path, 500, "no capacity", {}, io.BytesIO(b"none"))
            return {"id": "pod2"}
    monkeypatch.setattr(runpod, "_api", api)
    pod = runpod.create_pod("tok", {**runpod.opts("gen"), "volume": {"name": "odd-signal-models", "size_gb": 120}})
    assert pod["id"] == "pod2"   # no GPU free next to the volume: a pod without it, models downloaded
