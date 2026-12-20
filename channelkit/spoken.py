"""QA: the film says the words of the current script (founder 2026-12-19).

The goosebumps Short was filmed from a script that changed while the Mac was rendering: the script on main had
dropped "Before you blame the wind, stop. Why?", the film still said it, and QA passed because it only read the
script. Two checks close that:

- voice.json records the exact text the narration was made from (`spoken_text`). It must equal the beats of the
  current script.json, so a film made from an older script fails here and in publish_decision.
- The film's own audio is transcribed offline (pocketsphinx, already on the Mac for caption alignment). The
  transcript must not hold the stock "Before you ..., stop" line, and must carry most of the script's words.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Callable

NAME = "filmed words match the script"
STOCK_SAID = re.compile(r"\bbefore you\b(?:\s+\S+){0,5}?\s+stop\b", re.I)
MIN_RECALL = 0.5   # pocketsphinx under a music bed hears about 70% of the script's longer words


def script_text(v) -> str | None:
    s = v.read("script.json", None)
    beats = (s or {}).get("beats") or []
    return "\n".join(b.get("text", "") for b in beats) if beats else None


def matches_script(v) -> tuple[bool | None, str]:
    """(True, ...) when the narration was made from the current script, (False, why) when not, (None, ...) when the
    narration predates the record."""
    said = (v.read("voice.json", {}) or {}).get("spoken_text")
    if said is None:
        return None, "narration made before spoken_text was recorded"
    now = script_text(v)
    if now is None:
        return None, "no script beats"
    if said.strip() != now.strip():
        old = [l for l in said.splitlines() if l not in now.splitlines()]
        return False, "the narration was made from an older script" + (f' (it says "{old[0]}")' if old else "")
    return True, "narration made from the current script"


def film_file(v) -> Path | None:
    for p in (v.dir / "render" / "short-youtube.mp4", v.dir / "render" / "long.mp4",
              v.dir / "narration.wav", v.dir / "narration.mp3"):
        if p.exists():
            return p
    return None


def transcribe(path: Path) -> str | None:
    """Offline transcript of a film's audio, or None when pocketsphinx or ffmpeg is missing."""
    try:
        from pocketsphinx import Decoder
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
    except Exception:  # noqa: BLE001 - no transcript; the spoken_text check still runs
        return None
    d = Decoder(samprate=16000, loglevel="FATAL")
    d.start_utt(); d.process_raw(raw, full_utt=True); d.end_utt()
    hyp = d.hyp()
    return hyp.hypstr if hyp else ""


def _long_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z']+", text.lower()) if len(w) > 3]


def check(v, listen: Callable[[Path], str | None] = transcribe) -> dict[str, Any]:
    if getattr(v, "kind", "short") != "short":
        return {"name": NAME, "ok": True, "detail": "not applicable"}
    problems, notes = [], []
    same, why = matches_script(v)
    (problems if same is False else notes).append(why)
    film = film_file(v)
    heard = listen(film) if film else None
    if heard is None:
        notes.append("no transcript (no film audio or no pocketsphinx)")
    else:
        script = script_text(v) or ""
        stock = STOCK_SAID.search(heard)
        if stock and not STOCK_SAID.search(script):
            problems.append(f'the film says the stock line ("{stock.group(0)}") that the script no longer has')
        want = set(_long_words(script))
        got = set(_long_words(heard))
        if want:
            recall = len(want & got) / len(want)
            line = f"transcript hears {recall:.0%} of the script's longer words"
            (problems if recall < MIN_RECALL else notes).append(line + (" (another script?)" if recall < MIN_RECALL else ""))
        v.write("transcript.json", {"film": film.name, "text": heard})
    return {"name": NAME, "ok": not problems, "detail": "; ".join(problems or notes)}
