"""Render 3D shots on a rented RunPod GPU: create a pod, send the job, wait, download the clips, delete the pod.

The pod is always deleted (try/finally), and a run is refused before it starts if the month's GPU spend would
pass production.render3d.monthly_usd_cap. Needs RUNPOD_API_KEY (a repository secret; never committed). Runs in
GitHub Actions (.github/workflows/render3d.yml), which can reach RunPod's API (REST v2) and the pod's proxy address.
"""
from __future__ import annotations

import base64
import io
import json
import os
import secrets
import tarfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config, scene3d
from .video import Video

API = "https://api.runpod.io/v2"   # REST API v2 (v1 at rest.runpod.io no longer resolves)
WORKER = Path(__file__).with_name("runpod_worker.py")
UA = "odd-signal-render/1.0"   # the pod proxy (Cloudflare) refuses Python's default user agent with 403
SYSTEM_LIBS = "gcc libc6-dev ffmpeg libxi6 libxkbcommon0 libsm6 libgl1 libxxf86vm1 libxfixes3 libxrender1 libegl1"


def opts(engine: str = "3d", v: Video | None = None) -> dict[str, Any]:
    o = {"gpu": "NVIDIA GeForce RTX 4090", "cloud": "COMMUNITY", "usd_per_hour": 0.89, "monthly_usd_cap": 30.0,
         "max_minutes_per_job": 60, "image": "python:3.13-slim-bookworm", "disk": 30,
         **scene3d.settings().get("runpod", {})}
    if engine == "gen":  # bigger GPU memory and disk for the AI models; the monthly cap stays shared
        from . import genvideo
        o.update({k: x for k, x in genvideo.settings(v)["runpod"].items() if k != "monthly_usd_cap"})
    return o


def pod_body(token: str, o: dict[str, Any] | None = None, gpu: str | None = None, cloud: str | None = None,
             volume: dict[str, str] | None = None) -> dict[str, Any]:
    """The create-pod request (REST v2): a plain Python image, system libraries for Blender, and our job server.
    With a network volume the pod runs in the volume's data center and keeps models and wheels on it."""
    o = o or opts()
    start = (f"apt-get update -qq && apt-get install -y -qq {SYSTEM_LIBS} >/dev/null && "
             "echo $WORKER_B64 | base64 -d > /worker.py && python /worker.py")
    body = {"name": f"odd-signal-3d-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}", "image": o["image"],
            "cloud": cloud or o["cloud"], "gpu": {"id": gpu or o["gpu"], "count": 1}, "disk": o.get("disk", 30), "ports": ["8000/http"],
            "args": json.dumps({"entrypoint": ["bash", "-c"], "cmd": [start]}),
            "env": {"JOB_TOKEN": token, "WORKER_B64": base64.b64encode(WORKER.read_bytes()).decode(),
                    "NVIDIA_DRIVER_CAPABILITIES": "all"}}
    if volume:
        body.update({"cloud": "SECURE", "dataCenterIds": [volume["dc"]],
                     "mounts": {"network": [{"volumeId": volume["id"], "path": VOLUME_PATH}]}})
        body["env"]["HF_HOME"] = f"{VOLUME_PATH}/hf"
    return body


def gpus(o: dict[str, Any] | None = None) -> list[str]:
    o = o or opts()
    return [o["gpu"], *o.get("fallback_gpus", [])]


def sweep() -> list[str]:
    """Delete leftover pods of ours (name odd-signal-*). Renders never overlap (the workflow's concurrency
    group), so any such pod still alive when a run starts is an orphan, e.g. from a cancelled run."""
    gone = []
    pods = _api("GET", "/pods") or []
    for p in pods if isinstance(pods, list) else pods.get("pods", []):
        if str(p.get("name", "")).startswith("odd-signal-"):
            _api("DELETE", f"/pods/{p['id']}"); gone.append(p["id"])
            print(f"deleted leftover pod {p['id']} ({p.get('name')})", flush=True)
    return gone


VOLUME_PATH = "/workspace"
AVAIL = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}


def pick_datacenter(o: dict[str, Any]) -> str:
    """The data center (with network volumes) where our GPUs are most available, the first GPU counting most."""
    dcs = _api("GET", "/catalog/datacenters?include=GPU_AVAILABILITY&networkVolumeTypes=STANDARD") or {}
    want = gpus(o)
    def score(dc):
        have = {g["id"]: AVAIL.get(g.get("availability"), 0) for g in dc.get("gpuAvailability", [])}
        return sum(have.get(g, 0) * (len(want) - i) for i, g in enumerate(want))
    ranked = sorted(dcs.get("dataCenters", []), key=score, reverse=True)
    if not ranked or score(ranked[0]) == 0:
        raise RuntimeError("no data center with network volumes has any of our GPUs")
    return ranked[0]["id"]


def ensure_volume(o: dict[str, Any]) -> dict[str, str] | None:
    """The engine's network volume ({id, dc}), created once where our GPUs are. None when not configured.
    It keeps the models (about 60 GB) between runs, so a run no longer spends 20 paid minutes downloading."""
    want = o.get("volume")
    if not want:
        return None
    vols = _api("GET", "/network-volumes") or []
    for v in vols if isinstance(vols, list) else vols.get("networkVolumes", vols.get("items", [])):
        if v.get("name") == want["name"]:
            return {"id": v["id"], "dc": v.get("dataCenterId") or v.get("dataCenter")}
    dc = pick_datacenter(o)
    v = _api("POST", "/network-volumes", {"name": want["name"], "size": want["size_gb"], "dataCenter": dc})
    print(f"created network volume {v.get('id')} ({want['size_gb']} GB in {dc}, about "
          f"{want['size_gb'] * VOLUME_USD_PER_GB_MONTH:.2f} USD a month)", flush=True)
    return {"id": v["id"], "dc": v.get("dataCenterId") or v.get("dataCenter") or dc}


VOLUME_USD_PER_GB_MONTH = 0.07


def create_pod(token: str, o: dict[str, Any]) -> dict[str, Any]:
    """Try the preferred GPU, then the fallbacks, each on the cheaper community cloud first and then the secure
    cloud; a capacity refusal moves on to the next one. With a network volume, first try every GPU in the
    volume's data center (secure cloud only); if none is free there, fall back to a pod without the volume."""
    last = None
    vol = None
    try:
        vol = ensure_volume(o)
    except (urllib.error.HTTPError, RuntimeError, KeyError) as e:
        print("network volume unavailable, downloading models this run:", e, flush=True)
    if vol:
        for g in gpus(o):
            try:
                pod = _api("POST", "/pods", pod_body(token, o, g, "SECURE", vol))
                pod["_gpu"], pod["_cloud"] = g, "SECURE"
                print(f"pod on {g} (SECURE, {vol['dc']}, with network volume)")
                return pod
            except urllib.error.HTTPError as e:
                last = f"{g} SECURE {vol['dc']}: HTTP {e.code} {e.read()[:200]!r}"
                print("no pod:", last)
    clouds = [o["cloud"]] + [c for c in ("COMMUNITY", "SECURE") if c != o["cloud"]]
    for g in gpus(o):
        for c in clouds:
            try:
                pod = _api("POST", "/pods", pod_body(token, o, g, c))
                pod["_gpu"], pod["_cloud"] = g, c
                print(f"pod on {g} ({c})")
                return pod
            except urllib.error.HTTPError as e:
                last = f"{g} {c}: HTTP {e.code} {e.read()[:200]!r}"
                print("no pod:", last)
    raise RuntimeError(f"no GPU pod could be created ({last})")


def _key() -> str:
    k = config.secret("RUNPOD_API_KEY")
    if not k:
        raise RuntimeError("RUNPOD_API_KEY is not set (add it as a repository secret)")
    return k


def _api(method: str, path: str, body: dict | None = None) -> Any:
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {_key()}", "Content-Type": "application/json",
                                          "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def _pod(pod_id: str, path: str, token: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(f"https://{pod_id}-8000.proxy.runpod.net{path}", data=data,
                                 method="POST" if data else "GET",
                                 headers={"X-Token": token, "User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def package(v: Video) -> bytes:
    root = scene3d.write_jobs(v)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        t.add(scene3d.BLENDER_DIR, arcname="blender",
              filter=lambda ti: None if "__pycache__" in ti.name else ti)
        t.add(root / "jobs", arcname="jobs")
    return buf.getvalue()


# ---- money: every pod's minutes go to data/<brand>/gpu.jsonl
def _ledger() -> Path:
    return config.data_dir() / "gpu.jsonl"


def month_usd(month: str | None = None) -> float:
    month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    p = _ledger()
    if not p.exists():
        return 0.0
    return round(sum(e["usd"] for e in map(json.loads, p.read_text().splitlines()) if e["at"].startswith(month)), 4)


def allow(o: dict[str, Any] | None = None) -> tuple[bool, str]:
    o = o or opts()
    worst = o["usd_per_hour"] * o["max_minutes_per_job"] / 60
    spent = month_usd()
    if spent + worst > o["monthly_usd_cap"]:
        return False, f"GPU spend this month {spent:.2f} + up to {worst:.2f} would pass the cap {o['monthly_usd_cap']:.2f} USD"
    return True, f"GPU spend this month {spent:.2f} of {o['monthly_usd_cap']:.2f} USD"


def record(video_id: str, minutes: float, o: dict[str, Any] | None = None) -> dict[str, Any]:
    o = o or opts()
    e = {"at": datetime.now(timezone.utc).isoformat(), "video": video_id, "gpu": o["gpu"],
         "minutes": round(minutes, 2), "usd": round(minutes / 60 * o["usd_per_hour"], 4)}
    _ledger().parent.mkdir(parents=True, exist_ok=True)
    with _ledger().open("a") as f:
        f.write(json.dumps(e) + "\n")
    return e


def render(v: Video, preview: bool = False, engine: str = "3d") -> list[Path]:
    o = opts(engine, v)
    ok, why = allow(o)
    if not ok:
        raise RuntimeError(why)
    if engine == "gen":
        from . import genvideo
        job = genvideo.package(v)
    else:
        job = package(v)
    token = secrets.token_urlsafe(24)
    try:
        sweep()
    except Exception as e:  # never block a render on the sweep; say so
        print("leftover sweep failed:", e, flush=True)
    pod = create_pod(token, o)
    pid, t0 = pod["id"], time.time()
    o = {**o, "gpu": pod.get("_gpu", o["gpu"]), "cloud": pod.get("_cloud", o["cloud"])}
    try:  # bill what RunPod actually charges for the GPU it gave us (secure cloud costs more)
        info = pod if pod.get("costPerHr") else _api("GET", f"/pods/{pid}")
        if info.get("costPerHr"):
            o["usd_per_hour"] = float(info["costPerHr"])
    except Exception as e:
        print("price lookup failed, using the configured price:", e, flush=True)
    print(f"pod {pid} started ({o['gpu']}, {o['cloud']}); {why}")
    try:
        deadline = t0 + o["max_minutes_per_job"] * 60
        up_by = t0 + 15 * 60   # setup (image, apt) takes a few minutes; past 15 something is wrong
        seen = set()
        while True:  # wait for the job server to answer
            try:
                _pod(pid, "/status", token); break
            except urllib.error.HTTPError as e:
                why = f"HTTP {e.code}"
                if why not in seen:
                    seen.add(why); print("waiting for pod:", why, e.read()[:200], flush=True)
            except (urllib.error.URLError, OSError) as e:
                if "net" not in seen:
                    seen.add("net"); print("waiting for pod:", e, flush=True)
            if time.time() > min(deadline, up_by):
                raise TimeoutError(f"pod did not answer within {round((time.time() - t0) / 60)} minutes ({', '.join(sorted(seen))})")
            time.sleep(10)
        print(f"pod answered after {round((time.time() - t0) / 60, 1)} min", flush=True)
        last_line = ""
        _pod(pid, "/job", token, job, {"X-Preview": "1" if preview else "0", "Content-Type": "application/gzip"})
        while True:
            st = json.loads(_pod(pid, "/status", token))
            if st["state"] in ("done", "failed"):
                break
            if time.time() > deadline:
                print("\n".join(st["log"][-30:]))
                raise TimeoutError(f"render passed {o['max_minutes_per_job']} minutes; stopped")
            if st["log"] and st["log"][-1] != last_line:
                last_line = st["log"][-1]; print("pod:", last_line[:200], flush=True)
            time.sleep(15)
        print("\n".join(st["log"][-60:]))
        if st["state"] == "failed":
            raise RuntimeError("render failed on the pod (log above)")
        out = v.dir / "render" / engine
        with tarfile.open(fileobj=io.BytesIO(_pod(pid, "/result", token)), mode="r:gz") as t:
            t.extractall(out, filter="data")
        if engine == "gen":
            return sorted(out.glob("b*/clip.mp4")) + sorted(out.glob("b*/still.png"))
        return sorted(out.glob("b*/clip.mp4")) if not preview else sorted(out.glob("b*/preview_*.png"))
    finally:
        try:
            _api("DELETE", f"/pods/{pid}")
        finally:
            e = record(v.id, (time.time() - t0) / 60, o)
            print(f"pod {pid} deleted after {e['minutes']} min, {e['usd']} USD")
