#!/usr/bin/env python3
"""Parity check: does this checkout make the same decisions for a brand as a base git ref (normally main)?

The multi-brand work (one engine, one config folder per brand, a choice of production mode) must leave
My Brand's behaviour exactly as it is. This tool proves it before anything switches over:

    python tools/parity.py compare --base origin/main            # My Brand, every video
    python tools/parity.py compare --base origin/main --brand <slug>

`compare` checks out the base ref in a temporary git worktree, copies the brand's videos/ and data/ folders
from this checkout into two scratch folders (QA writes qa.json, so neither tree is touched), runs `snapshot`
in both trees with the same fixed clock, and prints every difference. Exit 0 = identical.

What a snapshot holds, per video: the full QA result (every check's verdict and detail), the publish decision,
the YouTube, TikTok and Instagram request bodies, the per-platform AI labels and the 3D film check. Per brand:
the palette and the owner. Errors are recorded as values, so a new crash is a difference too.

It reads nothing from the network, writes only to temporary folders and changes no production file.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CLOCK = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)   # fixed, so both sides see the same day


def _safe(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001  a crash is a result to compare, not a reason to stop
        return {"error": f"{type(e).__name__}: {e}"}


def snapshot(root: Path, brand: str, videos: Path, data: Path) -> dict:
    sys.path.insert(0, str(root))
    from channelkit import config, film, policy, publish, video  # noqa: E402

    config.select(brand)
    config.videos_dir = lambda: videos            # scratch copies; QA writes qa.json there
    config.data_dir = lambda: data
    import channelkit
    assert Path(channelkit.__file__).resolve().is_relative_to(root.resolve()), f"imported {channelkit.__file__}, not {root}"
    out: dict = {"brand": {"palette": _safe(config.palette), "owner": _safe(config.owner)}, "videos": {}}
    for v in video.all_videos():
        def qa(v=v):
            r = policy.qa(v, day=CLOCK)
            r.pop("checked_at", None)
            return r
        rec = {"qa": _safe(qa)}
        ai = bool((rec["qa"] or {}).get("contains_synthetic_media")) if isinstance(rec["qa"], dict) else False
        rec["publish_decision"] = _safe(lambda v=v: list(policy.publish_decision(v)))
        rec["youtube_body"] = _safe(lambda v=v: publish.build_body(v, CLOCK))
        rec["tiktok_post_info"] = _safe(lambda v=v: publish.tiktok_post_info(v, ai))
        rec["instagram_container"] = _safe(lambda v=v: publish.instagram_container(v, ai))
        rec["ai_flags"] = _safe(lambda v=v: publish.ai_flags(v, ai))
        rec["film_check"] = _safe(lambda v=v: film.check(v))
        out["videos"][v.id] = rec
    return out


def _diff(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            p = f"{path}.{k}" if path else str(k)
            if k not in a:
                out.append(f"+ {p}: only in this checkout: {json.dumps(b[k])[:200]}")
            elif k not in b:
                out.append(f"- {p}: only in base: {json.dumps(a[k])[:200]}")
            else:
                out += _diff(a[k], b[k], p)
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _diff(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"~ {path}: base {json.dumps(a)[:200]} != this {json.dumps(b)[:200]}"]


def _run_snapshot(tree: Path, brand: str, scratch: Path) -> dict:
    videos, data = scratch / "videos", scratch / "data"
    src_v, src_d = HERE / "videos" / brand, HERE / "data" / brand
    shutil.copytree(src_v, videos) if src_v.exists() else videos.mkdir(parents=True)
    shutil.copytree(src_d, data) if src_d.exists() else data.mkdir(parents=True)
    out = scratch / "snapshot.json"
    # This file's own snapshot code runs in both trees, so only the engine under test differs.
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "snapshot", "--root", str(tree), "--brand", brand,
                    "--videos", str(videos), "--data", str(data), "--out", str(out)], cwd=tree, check=True)
    return json.loads(out.read_text(encoding="utf-8"))


def compare(base: str, brand: str) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="parity-") as tmp:
        t = Path(tmp)
        wt = t / "base"
        subprocess.run(["git", "worktree", "add", "--detach", str(wt), base], cwd=HERE, check=True,
                       capture_output=True)
        try:
            a = _run_snapshot(wt, brand, t / "a")
            b = _run_snapshot(HERE, brand, t / "b")
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=HERE, capture_output=True)
    if not a["videos"]:
        return [f"no videos found for brand {brand!r}: nothing was compared"]
    return _diff(a, b)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="compare this checkout with a base ref")
    c.add_argument("--base", default="origin/main")
    c.add_argument("--brand", default="my-brand")
    s = sub.add_parser("snapshot", help="(internal) write one tree's decisions as JSON")
    s.add_argument("--root", required=True)
    s.add_argument("--brand", required=True)
    s.add_argument("--videos", required=True)
    s.add_argument("--data", required=True)
    s.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "snapshot":
        snap = snapshot(Path(args.root), args.brand, Path(args.videos), Path(args.data))
        Path(args.out).write_text(json.dumps(snap, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        return 0
    diffs = compare(args.base, args.brand)
    for d in diffs:
        print(d)
    print(f"parity {args.brand} vs {args.base}: " + ("IDENTICAL" if not diffs else f"{len(diffs)} difference(s)"))
    return 0 if not diffs else 1


if __name__ == "__main__":
    sys.exit(main())
