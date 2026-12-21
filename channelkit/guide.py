"""The guided setup: questions about the owner's intention, the choices in plain words, and a recommendation.

Everything it says comes from one data file, channelkit/setup_guide.yaml (questions, choices, rules, sources).
The AI assistant that installs a new brand asks the intention questions one at a time, runs `recommend`, explains
the pick, and passes the owner's final choices to `python -m channelkit init`.

    python -m channelkit.guide questions                 # the intention questions
    python -m channelkit.guide choices                   # every look, presenter, voice and filming option
    python -m channelkit.guide recommend --why teach --on-camera no --time none --money zero [--json]
    python -m channelkit.guide voices                    # the free voices, with sample links
    python -m channelkit.guide get-voice en_GB-cori-high # download a free voice to brands/<brand>/voices/
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DATA = Path(__file__).with_name("setup_guide.yaml")
ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("presenter", "look", "voice", "film", "script")


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    return yaml.safe_load(DATA.read_text(encoding="utf-8"))


def questions() -> list[dict[str, Any]]:
    return load()["intention"]


def answers(given: dict[str, Any]) -> dict[str, Any]:
    """The owner's answers, with each choice question's default filled in. Raises ValueError on an unknown choice."""
    out: dict[str, Any] = {}
    for q in questions():
        v = given.get(q["key"])
        if q.get("free_text"):
            out[q["key"]] = v or ""
            continue
        v = v if v not in (None, "") else q["default"]
        if v not in q["choices"]:
            raise ValueError(f"{q['key']}: one of {', '.join(q['choices'])} (got {v!r})")
        out[q["key"]] = v
    return out


def _matches(when: dict[str, Any], a: dict[str, Any]) -> bool:
    return all(a.get(k) in (v if isinstance(v, list) else [v]) for k, v in when.items())


def voice_path(voice_id: str) -> str:
    """en_GB-cori-high -> en/en_GB/cori/high (the folder in the Piper voices repo)."""
    lang, name, quality = voice_id.split("-")
    return f"{lang.split('_')[0]}/{lang}/{name}/{quality}"


def sample_url(voice_id: str) -> str:
    return load()["voices"]["sample_url"].format(path=voice_path(voice_id), id=voice_id)


def model_url(voice_id: str) -> str:
    return load()["voices"]["model_url"].format(path=voice_path(voice_id), id=voice_id)


def recommend(given: dict[str, Any]) -> dict[str, Any]:
    """The recommended setup for these answers: presenter, look (production mode), voice, where to film, script
    preset, each with the reasons that picked it."""
    d, a = load(), answers(given)
    pick: dict[str, Any] = {}
    why: list[str] = []
    for rule in d["recommend"]:
        if not _matches(rule.get("when", {}), a):
            continue
        new = {k: v for k, v in rule["set"].items() if k not in pick}
        pick.update(new)
        main_ = {"presenter", "look"} & set(rule["set"])
        if new and (not main_ or main_ & set(new)):  # its reason holds only if it picked what it is about
            why.append(rule["why"])
    presenter = d["presenters"][pick["presenter"]]
    if pick["look"] not in presenter["modes"]:
        pick["look"] = presenter["modes"][0]
    if d["looks"][pick["look"]]["machine"] == "github":
        pick["film"] = "github"
    elif pick["film"] == "github":
        pick["film"] = "gpu" if a["money"] != "zero" else "mac"
    voice = {"free": d["voices"]["default"], "own": "record"}.get(pick["voice"], pick["voice"])
    return {
        **pick, "voice": voice, "mascot": presenter["mascot"],
        "gpu_cap": d["film"]["gpu_cap_default"] if pick["film"] == "gpu" else 0,
        "script_rules": d["script_presets"][pick["script"]]["rules"],
        "labels": {"presenter": presenter["label"], "look": d["looks"][pick["look"]]["label"],
                   "voice": voice_label(voice), "film": d["film"][pick["film"]],
                   "script": d["script_presets"][pick["script"]]["label"]},
        "why": why, "answers": a,
    }


def voice_label(voice: str) -> str:
    v = load()["voices"]
    if voice in v["free"]:
        return v["free"][voice]["label"]
    return v["other"].get(voice, voice)


def init_flags(rec: dict[str, Any]) -> list[str]:
    """The `channelkit init` flags for a recommendation (the assistant adds slug, name, niche and the rest)."""
    return ["--presenter", rec["presenter"], "--mode", rec["look"], "--voice", rec["voice"], "--film", rec["film"],
            "--gpu-cap", str(rec["gpu_cap"]), "--script", rec["script"]]


def get_voice(voice_id: str, dest: Path | None = None) -> Path:
    """Download a free voice (.onnx and its .onnx.json) to brands/<brand>/voices/, once. Returns the .onnx path."""
    if voice_id not in load()["voices"]["free"]:
        raise ValueError(f"not one of the free voices: {', '.join(load()['voices']['free'])}")
    if dest is None:
        from . import config
        dest = config.brand_dir() / "voices"   # production.tts_voice_id is voices/<id>.onnx, relative to the brand
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{voice_id}.onnx"
    for url, path in ((model_url(voice_id), out), (model_url(voice_id) + ".json", Path(str(out) + ".json"))):
        if path.exists() and path.stat().st_size > 0:
            continue
        req = urllib.request.Request(url, headers={"User-Agent": "channelkit-setup/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310 - fixed https host from the data file
            tmp = path.with_suffix(path.suffix + ".part")
            tmp.write_bytes(r.read())
            tmp.replace(path)
    return out


def describe() -> str:
    d = load()
    lines = ["Who is on screen:"] + [f"  {k}: {v['label']}" + (f" ({v['needs']})" if v.get("needs") else "")
                                      for k, v in d["presenters"].items()]
    lines += ["How videos look:"] + [f"  {k}: {v['label']}; {v['cost']}; best for {v['best_for']}"
                                     for k, v in d["looks"].items()]
    lines += ["Voice (free, commercial use allowed):"] + [f"  {k}: {v['label']}  sample: {sample_url(k)}"
                                                         for k, v in d["voices"]["free"].items()]
    lines += [f"  {k}: {v}" for k, v in d["voices"]["other"].items()]
    lines += ["Where 3D films are made:"] + [f"  {k}: {v}" for k, v in d["film"].items() if k != "gpu_cap_default"]
    lines += ["Script shape:"] + [f"  {k}: {v['label']}" for k, v in d["script_presets"].items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m channelkit.guide")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("questions")
    sub.add_parser("choices")
    sub.add_parser("voices")
    r = sub.add_parser("recommend")
    for q in questions():
        r.add_argument(f"--{q['key'].replace('_', '-')}")
    r.add_argument("--json", action="store_true")
    g = sub.add_parser("get-voice")
    g.add_argument("voice")
    g.add_argument("--brand", help="brand slug (default: BRAND, brands/DEFAULT, or the only brand)")
    args = p.parse_args(argv)
    if args.cmd == "questions":
        for i, q in enumerate(questions(), 1):
            print(f"{i}. {q['question']}")
            for k, v in (q.get("choices") or {}).items():
                print(f"   {k}: {v}")
    elif args.cmd == "choices":
        print(describe())
    elif args.cmd == "voices":
        for k, v in load()["voices"]["free"].items():
            print(f"{k}: {v['label']} ({v['licence']})\n  sample: {sample_url(k)}")
        for k, v in load()["voices"]["other"].items():
            print(f"{k}: {v}")
    elif args.cmd == "recommend":
        try:
            rec = recommend({q["key"]: getattr(args, q["key"]) for q in questions()})
        except ValueError as e:
            print("NOT RECOMMENDED:", e)
            return 1
        if args.json:
            print(json.dumps(rec, indent=1, ensure_ascii=False))
            return 0
        for k in FIELDS:
            print(f"{k}: {rec['labels'][k]}")
        print("\nWhy:")
        for w in rec["why"]:
            print(f"- {w}")
        print("\ninit flags: " + " ".join(init_flags(rec)))
    elif args.cmd == "get-voice":
        try:
            from . import config
            config.select(args.brand)
            print(get_voice(args.voice))
        except (ValueError, OSError) as e:
            print("NOT DOWNLOADED:", e)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
