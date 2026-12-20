"""The weekly long video: one 3D film of 8 to 12 minutes, made on the Mac one chapter at a time (founder 2026-12-17).

A long video's script.json has the usual `beats` and a `chapters` list that splits them:

    "chapters": [{"title": "The hole nobody notices", "beats": [0, 6]}, {"title": "...", "beats": [6, 13]}, ...]

`beats` is [first, end) over the script's beats; the chapters cover every beat once, in order. A chapter is about
one to two minutes, so the Mac films it in one run like a Short (docs/explainer-3d-long-brief.md), and only when
the Shorts are far enough ahead (`may_film_long`): the 3 Shorts a day always come first.

  python -m channelkit long next <id> --work DIR       # index of the next chapter to film, or "" when all are done
  python -m channelkit long prepare <id> N --work DIR  # the chapter's own script, words and narration slice
  python -m channelkit long assemble <id> --work DIR   # join the chapters, master to -14 LUFS, chapter list

Each chapter is filmed into DIR/<id>/chapters/NN/ (the skill's project folder) and hands back NN/chapter.mp4.
Nothing of a chapter enters git: only the joined, mastered render/long.mp4 goes on, through a release asset.
Python 3 standard library plus ffmpeg.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LONG_LUFS = -14.0               # YouTube's own level; -11 is for phones and Shorts (film.TARGET_LUFS)
LONG_LUFS_RANGE = (-15.5, -12.5)
CHAPTERS = (4, 10)              # YouTube shows chapters from 3; one every 1 to 2 minutes reads well
CHAPTER_MIN_SECONDS = 10        # YouTube's own minimum length of a chapter
MASCOT_MAX_PER_CHAPTER = 3         # The mascot hosts: it opens each chapter and comes back at most twice more
SHORTS_AHEAD = 6                # the Mac films a chapter any time with this many Shorts already scheduled ahead
NIGHT_UTC = (0, 6)              # ...and every night (a chapter starting 00:00-06:59 UTC) with NIGHT_AHEAD ahead,
NIGHT_AHEAD = 2                 # so the long video moves on even when Shorts are never 6 ahead (2 a day, 2026-12-18)


def _words(text: str) -> list[str]:
    return text.split()        # mascot_ar.word_timing splits beats the same way


def chapters(script: dict[str, Any]) -> list[dict[str, Any]]:
    return list(script.get("chapters") or [])


def chapter_problems(script: dict[str, Any]) -> list[str]:
    """What is wrong with the script's chapter list (empty when it is fine)."""
    beats = script.get("beats") or []
    chs = chapters(script)
    if not chs:
        return ["no chapters in script.json (a long video is filmed one chapter at a time)"]
    out = []
    if not CHAPTERS[0] <= len(chs) <= CHAPTERS[1]:
        out.append(f"{len(chs)} chapters (want {CHAPTERS[0]} to {CHAPTERS[1]})")
    pos = 0
    for i, c in enumerate(chs):
        span = c.get("beats") or []
        if not str(c.get("title", "")).strip():
            out.append(f"chapter {i} has no title")
        if len(span) != 2 or span[0] != pos or span[1] <= span[0]:
            out.append(f"chapter {i} beats {span} must start at beat {pos} and hold at least one beat")
            break
        pos = span[1]
    else:
        if pos != len(beats):
            out.append(f"the chapters end at beat {pos} but the script has {len(beats)} beats")
    return out


def chapter_dir(work: Path, vid: str, n: int) -> Path:
    return Path(work) / vid / "chapters" / f"{n:02d}"


def done(work: Path, vid: str, n: int) -> bool:
    return (chapter_dir(work, vid, n) / "chapter.mp4").is_file()


def next_chapter(script: dict[str, Any], work: Path, vid: str) -> int | None:
    for n in range(len(chapters(script))):
        if not done(work, vid, n):
            return n
    return None


def _first_word_index(script: dict[str, Any]) -> list[int]:
    """Index into the flat word list of each beat's first word."""
    out, j = [], 0
    for b in script.get("beats") or []:
        out.append(j)
        j += len(_words(b.get("text", "")))
    out.append(j)
    return out


def window(script: dict[str, Any], words: list[dict[str, float]], n: int, total: float) -> tuple[float, float]:
    """Start and end (seconds in the whole narration) of chapter n: from its first word (0 for the first chapter)
    to the next chapter's first word (the narration's end for the last), so no breath falls between chapters."""
    chs, first = chapters(script), _first_word_index(script)
    a, b = chs[n]["beats"]
    start = 0.0 if n == 0 else float(words[first[a]]["start"])
    end = total if n == len(chs) - 1 else float(words[first[b]]["start"])
    return round(start, 3), round(end, 3)


def prepare(script: dict[str, Any], words: list[dict[str, float]], n: int, narration: Path, out: Path,
            total: float) -> dict[str, Any]:
    """Write the chapter's own inputs into `out`, so filming it is exactly like filming a Short:
    script.json (its beats only), words.json (its words, from 0 s), narration.mp3 (its slice of the take)."""
    chs, first = chapters(script), _first_word_index(script)
    a, b = chs[n]["beats"]
    start, end = window(script, words, n, total)
    out.mkdir(parents=True, exist_ok=True)
    sub = {k: v for k, v in script.items() if k not in ("beats", "chapters", "answer_beat", "loop")}
    sub.update({"beats": script["beats"][a:b], "chapter": {"index": n, "of": len(chs), "title": chs[n]["title"]}})
    (out / "script.json").write_text(json.dumps(sub, indent=2, ensure_ascii=False) + "\n")
    mine = [{"word": w["word"], "start": round(float(w["start"]) - start, 3), "end": round(float(w["end"]) - start, 3)}
            for w in words[first[a]:first[b]]]
    (out / "words.json").write_text(json.dumps({"aligned": True, "words": mine}, indent=1) + "\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-to", str(end), "-i", str(narration),
                    "-c:a", "libmp3lame", "-q:a", "2", str(out / "narration.mp3")], check=True)
    info = {"index": n, "of": len(chs), "title": chs[n]["title"], "start": start, "end": end,
            "seconds": round(end - start, 3), "beats": [a, b]}
    (out / "chapter.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n")
    return info


def stamp(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def chapter_list(titles: list[str], lengths: list[float]) -> list[dict[str, Any]]:
    out, t = [], 0.0
    for title, sec in zip(titles, lengths):
        out.append({"title": title, "start": round(t, 3), "stamp": stamp(t)})
        t += sec
    return out


def description_block(chs: list[dict[str, Any]]) -> str:
    """YouTube makes chapters from a list of timestamps in the description that starts at 0:00."""
    return "\n".join(f"{c['stamp']} {c['title']}" for c in chs)


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def master_long(path: Path) -> dict[str, Any]:
    """film.master at YouTube's level instead of the phones' one."""
    from . import film
    old = film.TARGET_LUFS
    film.TARGET_LUFS = LONG_LUFS
    try:
        return film.master(path)
    finally:
        film.TARGET_LUFS = old


def assemble(v, work: Path) -> dict[str, Any]:
    """Join the chapter films in order into render/long.mp4 (picture copied, sound re-encoded so the joins are
    clean), master it to -14 LUFS, and write chapters.json for the description."""
    script = v.read("script.json", {}) or {}
    chs = chapters(script)
    files = [chapter_dir(work, v.id, n) / "chapter.mp4" for n in range(len(chs))]
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        raise FileNotFoundError(f"chapters not filmed yet: {', '.join(missing)}")
    out = v.dir / "render" / "long.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{f.resolve()}'\n" for f in files))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
                    str(out)], check=True)
    listing.unlink(missing_ok=True)
    level = master_long(out)
    lengths = [_duration(f) for f in files]
    data = {"chapters": chapter_list([c["title"] for c in chs], lengths), "seconds": round(sum(lengths), 2),
            "made": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "loudness": level.get("after")}
    v.write("chapters.json", data)
    return data


def check(v) -> dict[str, Any]:
    """QA for a long 3D film: every chapter filmed and checked like a Short (the mascot in it, talking, its pre-render
    gate and render checks clean), the chapter list YouTube can use, and the -14 LUFS master."""
    from . import film
    name = "3D long film (chapters, the mascot, music, loudness)"
    script = v.read("script.json", {}) or {}
    problems = list(chapter_problems(script))
    root = v.dir / "render" / "3d-film"
    for n in range(len(chapters(script))):
        d = root / f"ch{n:02d}"
        if not d.is_dir():
            problems.append(f"chapter {n}: no film was handed back (render/3d-film/ch{n:02d}/)")
            continue
        mascot = film._read_json(d / "mascot.json") or {}
        k = mascot.get("scenes_with_mascot") or 0
        if not k:
            problems.append(f"chapter {n}: The mascot is in no scene")
        elif k > MASCOT_MAX_PER_CHAPTER:
            problems.append(f"chapter {n}: The mascot is in {k} scenes (at most {MASCOT_MAX_PER_CHAPTER})")
        elif not mascot.get("talks"):
            problems.append(f"chapter {n}: The mascot never talks")
        pre = film._read_json(d / "qc" / "prerender.json") or film._read_json(d / "prerender.json")
        if not pre:
            problems.append(f"chapter {n}: no pre-render gate (qc/prerender.json)")
        else:
            bad = film._pre_items_not_true(pre)
            if bad:
                problems.append(f"chapter {n}: pre-render items not true: " + ", ".join(bad))
        problems += [f"chapter {n}: {p}" for p in film._qc_reports(d, pre)]
    chs = (v.read("chapters.json", {}) or {}).get("chapters") or []
    if not chs:
        problems.append("no chapters.json (python -m channelkit long assemble)")
    else:
        starts = [c["start"] for c in chs] + [(v.read("chapters.json", {}) or {}).get("seconds", 0)]
        short = [i for i in range(len(chs)) if starts[i + 1] - starts[i] < CHAPTER_MIN_SECONDS]
        if chs[0]["start"] != 0 or short:
            problems.append(f"chapters YouTube would refuse (first at 0:00, each {CHAPTER_MIN_SECONDS} s or more)")
    film_file = v.dir / "render" / "long.mp4"
    if film_file.exists():
        lufs = film.loudness(film_file)
        if lufs is None or not LONG_LUFS_RANGE[0] <= lufs <= LONG_LUFS_RANGE[1]:
            problems.append(f"loudness {lufs} LUFS, want {LONG_LUFS} (python -m channelkit long assemble)")
    else:
        problems.append("no render/long.mp4")
    detail = "; ".join(problems) or f"{len(chs)} chapters filmed and checked; the mascot hosts; mastered to {LONG_LUFS} LUFS"
    return {"name": name, "ok": not problems, "detail": detail}


def shorts_ahead(videos, now: datetime | None = None) -> int:
    """Shorts already uploaded and waiting for their public time."""
    now = now or datetime.now(timezone.utc)
    n = 0
    for v in videos:
        if v.kind != "short":
            continue
        pub = v.read("publish.json", {}) or {}
        at = pub.get("publish_at")
        try:
            if at and datetime.fromisoformat(at) > now:
                n += 1
        except ValueError:
            continue
    return n


def may_film_long(videos, shorts_ready: int, now: datetime | None = None, ahead: int = SHORTS_AHEAD) -> bool:
    """The Mac films a long chapter only when no Short is waiting to be filmed, or when enough Shorts are already
    scheduled ahead that a chapter's few hours cannot leave a Short slot empty. At night (the London slots are
    13:00 and 19:00) two Shorts ahead cover the next day, so the night goes to the long video's next chapter."""
    now = now or datetime.now(timezone.utc)
    n = shorts_ahead(videos, now)
    night = NIGHT_UTC[0] <= now.hour <= NIGHT_UTC[1]
    return shorts_ready == 0 or n >= ahead or (night and n >= NIGHT_AHEAD)

