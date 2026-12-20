"""Forced alignment of the narration: where each script word is actually spoken.

The old timing spread characters evenly over speech and snapped phrases to pauses; on the cats Short
that put some captions 2.5 s early. Here pocketsphinx (offline, its English model ships in the wheel,
no account or download) aligns the known script against the audio, word by word. Words its dictionary
lacks get a rough letter-to-sound pronunciation, which is enough to align a known text.

align(texts, audio, sr) -> per-word [{word, startMs, endMs}] in script order, or None if alignment fails
(the caller then falls back to the pause-snapping estimate).
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SYMBOLS = {"%": "percent", "&": "and", "+": "plus", "x": "times", "°": "degrees", "$": "dollars"}


def number_words(n: int) -> list[str]:
    if n < 20:
        return [ONES[n]]
    if n < 100:
        return [TENS[n // 10]] + ([ONES[n % 10]] if n % 10 else [])
    if n < 1000:
        return [ONES[n // 100], "hundred"] + (number_words(n % 100) if n % 100 else [])
    if n < 1_000_000:
        return number_words(n // 1000) + ["thousand"] + (number_words(n % 1000) if n % 1000 else [])
    return number_words(n // 1_000_000) + ["million"] + (number_words(n % 1_000_000) if n % 1_000_000 else [])


def spoken(word: str) -> list[str]:
    """How a script word is said: '16%' -> sixteen percent, '7x' -> seven times, "Don't," -> don't."""
    out = []
    for tok in re.findall(r"\d+(?:[.,]\d+)?|[a-zA-Z']+|[%&+°$]", word):
        if tok[0].isdigit():
            whole, _, frac = tok.replace(",", "").partition(".")
            out += number_words(int(whole)) + (["point"] + [ONES[int(c)] for c in frac] if frac else [])
        elif tok in SYMBOLS:
            out.append(SYMBOLS[tok])
        elif tok.lower() == "x" and out and out[-1] in ONES + TENS:
            out.append("times")
        else:
            t = tok.lower().strip("'")
            if t:
                out.append(t)
    return out


# rough letter-to-sound rules (longest match first) for words missing from the dictionary
G2P = [("tion", "SH AH N"), ("ough", "AO"), ("igh", "AY"), ("sch", "S K"), ("ch", "CH"), ("sh", "SH"),
       ("th", "TH"), ("ph", "F"), ("ck", "K"), ("ng", "NG"), ("qu", "K W"), ("ee", "IY"), ("ea", "IY"),
       ("oo", "UW"), ("ou", "AW"), ("ow", "OW"), ("ai", "EY"), ("ay", "EY"), ("oi", "OY"), ("au", "AO"),
       ("er", "ER"), ("ir", "ER"), ("ur", "ER"), ("ar", "AA R"), ("or", "AO R"), ("a", "AE"), ("e", "EH"),
       ("i", "IH"), ("o", "AA"), ("u", "AH"), ("y", "IY"), ("b", "B"), ("c", "K"), ("d", "D"), ("f", "F"),
       ("g", "G"), ("h", "HH"), ("j", "JH"), ("k", "K"), ("l", "L"), ("m", "M"), ("n", "N"), ("p", "P"),
       ("r", "R"), ("s", "S"), ("t", "T"), ("v", "V"), ("w", "W"), ("x", "K S"), ("z", "Z")]


def guess_phones(word: str) -> str:
    w, out = re.sub(r"[^a-z]", "", word.lower()), []
    while w:
        for k, ph in G2P:
            if w.startswith(k):
                if not (out and out[-1] == ph):  # doubled letters are one sound
                    out.append(ph)
                w = w[len(k):]
                break
        else:
            w = w[1:]
    return " ".join(out) or "AH"


def align(texts: list[str], audio: np.ndarray, sr: int) -> list[dict[str, Any]] | None:
    try:
        from pocketsphinx import Decoder
    except ImportError:
        return None
    script = [w for t in texts for w in t.split()]
    said = [spoken(w) for w in script]
    tokens = [s for toks in said for s in toks]
    if not tokens:
        return None
    d = Decoder(samprate=16000, loglevel="FATAL")
    for t in set(tokens):
        if d.lookup_word(t) is None:
            d.add_word(t, guess_phones(t), True)
    # resample to 16 kHz mono int16
    n = int(len(audio) * 16000 / sr)
    pcm = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
    raw = (np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes()
    try:
        d.set_align_text(" ".join(tokens))
        d.start_utt(); d.process_raw(raw, full_utt=True); d.end_utt()
        seg = [(s.word, s.start_frame / 100, s.end_frame / 100) for s in d.seg()]
    except Exception:
        return None
    spoken_words = [(re.sub(r"\(\d+\)$", "", w), s, e) for w, s, e in seg if not w.startswith("<") and w not in ("[NOISE]",)]
    if len(spoken_words) != len(tokens) or any(a != b for (a, _, _), b in zip(spoken_words, tokens)):
        return None
    out, k, last = [], 0, 0.0
    for w, toks in zip(script, said):
        if toks:
            s, e = spoken_words[k][1], spoken_words[k + len(toks) - 1][2]
            k += len(toks); last = e
        else:
            s = e = last
        out.append({"word": w, "startMs": round(s * 1000), "endMs": round(e * 1000)})
    return out
