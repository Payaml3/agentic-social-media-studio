"""Sound and checks for the Mac 3D films (docs/explainer-3d-brief.md).

music()   writes the licence-free music bed the film mixes in, and records it (music.json).
master()  gives a finished video its final level: voice-forward, -11 LUFS, peaks under -1 dBTP. Phones play
          TikTok and Instagram without normalising, and -14 LUFS sounded too quiet there (founder 2026-12-13);
          YouTube turns louder videos down to its own level, so nothing is lost there.
loudness() measures a file's integrated loudness.
check()   the QA rule for 3D films: The mascot on screen and talking, a music bed, the master level, the pre-render gate,
          and the render check's own reports on the plate and on every final video with no flag left.
"""
from __future__ import annotations

import json
import re
import subprocess
import wave
from datetime import date
from pathlib import Path
from typing import Any

TARGET_LUFS = -11.0
LUFS_RANGE = (-12.5, -9.5)


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def music(v, out: Path, narration: Path, tail: float = 4.0) -> Path:
    import numpy as np

    from . import mascot_ar

    seconds = _duration(narration) + tail
    bed = mascot_ar.music_bed(seconds)
    bed = bed / max(1e-9, np.abs(bed).max()) * 0.8
    raw = out.with_suffix(".raw.wav")
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(mascot_ar.SR)
        w.writeframes((bed * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-2", "-ar", str(mascot_ar.SR),
                    "-ac", "2", str(out)], check=True)
    raw.unlink(missing_ok=True)
    v.write("music.json", {"file": out.name, "seconds": round(seconds, 2), "source": "synthesised (channelkit.mascot_ar)"})
    return out


def loudness(path: Path) -> float | None:
    res = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", res.stderr)
    return float(found[-1]) if found else None


def master(path: Path) -> dict[str, Any]:
    """Re-level one finished video in place (two-pass loudnorm, picture copied untouched)."""
    first = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af",
                            f"loudnorm=I={TARGET_LUFS}:TP=-1:LRA=9:print_format=json", "-vn", "-f", "null", "-"],
                           capture_output=True, text=True, check=True).stderr
    m = json.loads(first[first.rindex("{"):first.rindex("}") + 1])
    af = (f"loudnorm=I={TARGET_LUFS}:TP=-1:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=false")
    tmp = path.with_suffix(".master.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-map", "0", "-c:v", "copy", "-af", af,
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(path)
    return {"file": str(path), "before": float(m["input_i"]), "after": loudness(path)}


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


MASCOT_MAX_SHOTS = 3   # founder 2026-12-16: The mascot narrates and appears 2 or 3 times
PRE_INFO = ("hook", "profile", "notes", "evidence")   # prerender.json keys that are information, not yes/no items


# Items every film must carry, from the day each became required. text_legible (founder 2026-12-17: the text
# in the films was hard to read on a phone) starts two days after the rule, so renders already running on the
# old brief are not failed for a key they were never asked for.
# first_frame_readable and strangest_claim_first (founder 2026-12-17, target 80% stayed to watch): the ear-wax
# Short opened on a yellow blob and 85% swiped away; the Shorts that opened on a plain, nameable thing kept 36-58%.
# Founder 2026-12-17 22:50 UTC: every rule applies from the very next film. The brief each film run reads already
# asks for all three; these dates are QA's hard stop. The film running since 17:47 UTC started on a brief with
# first_frame_readable but without text_legible and strangest_claim_first, so those two are enforced from the 19th.
# (Keyed on the check date, not on `created`: the next films are scripts written on 16 Dec.)
# you_opener, person_first_frame and shot_pace (founder 2026-12-18, from the competitor browser pass, PR 238): the
# viral Shorts open on a person or hand doing the thing, with a second-person first line and a twist, and cut every
# 0.7 to 1.5 s. Required from the next film.
PRE_REQUIRED = {"first_frame_readable": "2026-12-17", "text_legible": "2026-12-19", "strangest_claim_first": "2026-12-19",
                "you_opener": "2026-12-19", "person_first_frame": "2026-12-19", "shot_pace": "2026-12-19",
                "headline_open_loop": "2026-12-20", "headline_changes": "2026-12-20", "person_by_3s": "2026-12-20",
                "experience_first_line": "2026-12-22", "no_inside_body_before_3s": "2026-12-22",
                "fits_every_viewer": "2026-12-22", "plain_words": "2026-12-22", "loop_lands": "2026-12-22",
                "people_mpfb": "2026-12-22", "places_readable": "2026-12-22"}
# people_mpfb and places_readable (founder 2026-12-20, against a 5.4K-like 3D reel and realistic CG people): our
# people read as toys and some places left the viewer lost. From the 22nd, so renders on the older brief pass.
# plain_words and loop_lands (founder 2026-12-20, average % viewed as the goal): the retention graph fell hardest on
# lines that name a term instead of showing it ("It's called the photic sneeze reflex.") and none of the last 10
# Shorts went over 100% watched; some endings stopped on a question or an instruction instead of looping.
# experience_first_line, no_inside_body_before_3s and fits_every_viewer (founder 2026-12-20, retention as the main
# goal): the Shorts that kept 60-61% stayed to watch (belly button, eye crust, asparagus) opened on something the
# viewer owns and a line about something they have felt; the misses opened inside the body and said the answer
# ("Burps are mostly swallowed air." 26%, "1 gene sets your earwax type." 10%) or a line only some fit ("If you
# snore," 40%). From the 22nd, so renders started on the older brief are not failed.
# headline_open_loop, headline_changes and person_by_3s (founder 2026-12-18, the eye-crust Short against the 1M-view
# sample): its headline restated a fact, never changed, and named Ana only at 21 s. From the 20th, so a render that
# started on the older brief is not failed for keys it was never asked for.


def _pre_items_not_true(pre: dict, today: str | None = None) -> list[str]:
    """The yes/no items of prerender.json that are not true, then the required items it leaves out. Named
    information keys, and any key whose value is a dict (the agent's own evidence or notes, as the sneeze film
    wrote on 2026-12-16), are not items."""
    today = today or date.today().isoformat()
    bad = [k for k, val in pre.items() if k not in PRE_INFO and not isinstance(val, dict) and val is not True]
    return bad + [f"{k} (missing)" for k, since in PRE_REQUIRED.items() if k not in pre and today >= since]


def _qc_reports(film_dir: Path, pre: dict | None) -> list[str]:
    """The render check writes qc/report-plate.json and, per final video, qc/report-final.json, which the brief has
    the agent keep as qc/report-final-<platform>.json. Any flag left fails, except a soft-picture flag when the
    film was rendered in the softer `standard` profile (the brief picks it when the sharp one takes too long)."""
    allowed = {"sharpness"} if (pre or {}).get("profile") == "standard" else set()
    problems = []
    # Each report is read from qc/ first, then from beside prerender.json: the Mac's agent has handed them back
    # in either place (hiccups and sneeze films, 2026-12-16), and qc/ can exist without them.
    qc = film_dir / "qc"
    plate = _read_json(qc / "report-plate.json") or _read_json(film_dir / "report-plate.json")
    finals = sorted(qc.glob("report-final*.json")) or sorted(film_dir.glob("report-final*.json"))
    if plate is None:
        problems.append("no render check on the plate (qc/report-plate.json)")
    if not finals:
        problems.append("no render check on the final videos (qc/report-final-<platform>.json)")
    reports = [("plate", plate)] + [(p.stem.replace("report-final", "").strip("-") or "final", _read_json(p))
                                    for p in finals]
    for name, rep in reports:
        if rep is None:
            continue
        flags = [str(f.get("kind")) for f in rep.get("flags", []) if f.get("kind") not in allowed]
        if flags:
            problems.append(f"render check flags on the {name}: {', '.join(flags)}")
    return problems


def check(v) -> dict[str, Any]:
    """3D films only (render/3d-film exists): The mascot in the film, a music bed, and the master level."""
    name = "3D film (the mascot, music, loudness)"
    if getattr(v, "kind", "short") == "long" and (v.dir / "script.json").exists() and \
            "explainer-3d" in str((v.read("script.json", {}) or {}).get("renderer", "")):
        from . import longform   # the weekly long film is filmed and checked chapter by chapter
        return longform.check(v)
    if not (v.dir / "render" / "3d-film").is_dir():
        # A script written for the Mac's 3D film with no film handed back is an unfinished film, not another
        # format: the ears film (2026-12-16) stopped mid-render and QA passed it with nothing to publish.
        if "explainer-3d" in str((v.read("script.json", {}) or {}).get("renderer", "")):
            return {"name": name, "ok": False, "detail": "no 3D film was handed back (render/3d-film/ is missing): "
                    "the film did not finish"}
        return {"name": name, "ok": True, "detail": "not applicable"}
    problems = []
    mascot = v.read("mascot.json", {}) or {}
    n = mascot.get("scenes_with_mascot") or 0
    if not n:
        problems.append("the mascot is in no scene (build it with renderers/blender/mascot3d.py)")
    elif n > MASCOT_MAX_SHOTS:
        problems.append(f"the mascot is in {n} scenes (the narrator appears {MASCOT_MAX_SHOTS} times at most)")
    elif not mascot.get("talks"):
        problems.append("the mascot never talks (mascot3d.talk with the word timings)")
    if mascot.get("end_card"):
        problems.append("the film has an end card (dropped 2026-12-16: the last shot loops into the first)")
    pre = _read_json(v.dir / "render" / "3d-film" / "qc" / "prerender.json") or \
        _read_json(v.dir / "render" / "3d-film" / "prerender.json")
    if not pre:
        problems.append("no pre-render gate (qc/prerender.json)")
    else:
        hook = (pre.get("hook") or {}).get("score", 0)
        if hook < 9:
            problems.append(f"hook {hook}/10 before the render (need 9)")
        failed = _pre_items_not_true(pre)
        if failed:
            problems.append("pre-render items not true: " + ", ".join(failed))
    problems += _qc_reports(v.dir / "render" / "3d-film", pre)
    # music.json is written into the run's checkout, which a retry starts clean; a retry that reuses the first
    # run's bed (ears film, 2026-12-16) says so with prerender.json's music_ready (assets/music.wav exists).
    if not v.read("music.json") and not (pre or {}).get("music_ready") is True:
        problems.append("no music bed (python -m channelkit music)")
    film = v.dir / "render" / "short.mp4"
    if film.exists():
        lufs = loudness(film)
        if lufs is None or not LUFS_RANGE[0] <= lufs <= LUFS_RANGE[1]:
            problems.append(f"loudness {lufs} LUFS, want {TARGET_LUFS} (python -m channelkit master)")
    detail = "; ".join(problems) or f"the mascot in {mascot.get('scenes_with_mascot')} scene(s), talking; no end card; music bed; render checks clean; mastered"
    return {"name": name, "ok": not problems, "detail": detail}
