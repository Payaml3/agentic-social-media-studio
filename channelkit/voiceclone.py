"""Narration in the owner's cloned voice, made with Chatterbox (MIT licence, free).

Runs on the Mac render box before the 3D film (explainer3d workflow): the model needs ~4 GB of weights from
Hugging Face and a few minutes per Short on Apple Silicon. The reference is the owner's own recording in
brands/<brand>/voice/ (production.tts_voice_id). Chatterbox marks its output with an inaudible watermark;
every upload carries the AI label anyway.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

MIN_CALL_WORDS = 8           # a shorter call is merged into the one before: 4-word takes scored 0.84-0.87
WORDS_PER_CALL = 22          # a few sentences per call: steadier delivery than one phrase at a time
PAUSE_S = 0.12              # v5: tighter gaps between calls (was 0.2)


def chunks(texts: list[str], limit: int = WORDS_PER_CALL) -> list[str]:
    """Group beat texts into calls of at most `limit` words, never splitting a beat."""
    out, cur = [], ""
    for t in texts:
        t = t.strip()
        if not t:
            continue
        if cur and len((cur + " " + t).split()) > limit:
            out.append(cur)
            cur = t
        else:
            cur = (cur + " " + t).strip()
    if cur:
        if out and len(cur.split()) < MIN_CALL_WORDS:
            out[-1] = out[-1] + " " + cur   # a short last call sounds least like the founder (asparagus, 0.84)
        else:
            out.append(cur)
    return out


def device() -> str:
    import torch
    if torch.backends.mps.is_available():
        return "mps"
    return "cuda" if torch.cuda.is_available() else "cpu"


# Voice. The founder approved the first clone test and the first film's voice (settings of v1: exaggeration
# 0.6, cfg 0.5, only a level at the end). v2 and v3 shortened pauses with silenceremove, reshaped the tone and
# changed the settings, and the founder heard a different person (2026-12-13, 2026-12-14). v4 goes back to v1
# exactly, and makes the likeness surer: every chunk is generated TAKES times (fixed seeds) and the take whose
# speaker embedding is closest to the reference recording is kept. Nothing reshapes the voice afterwards; the
# film's level comes from the final master. Shorter gaps come from a shorter pause between chunks, not from
# cutting the voice. The raw take is kept as narration.raw.wav.
#
# Locked (founder 2026-12-14). v4 kept the founder's exact voice on the zip bomb film; v5 (founder 2026-12-14,
# same day) keeps that voice and makes it livelier: 7% faster with the pitch kept (ffmpeg atempo), shorter pauses,
# and a more excited first line (the hook) only. Every narration records how it was made in voice.json, and QA
# (check) fails a video whose voice drifts from this lock: another Chatterbox, other settings, another reference
# recording, a chunk less like the founder than MIN_LIKENESS, or a finished (sped-up) narration below MIN_FINAL.
# v5 also has a light American accent (founder 2026-12-14, "American, lock it"): Chatterbox's language model is
# prompted with the speech tokens of a CC0 American donor (production.tts_accent) and a speaker embedding halfway
# between the donor and the founder, while the decoder that makes the sound keeps the founder's own reference.
VERSION = "v6"                      # v6 (founder 2026-12-16): calmer, deadpan; v5's energy rated 6/10
CHATTERBOX = "0.1.7"
EXAGGERATION, CFG = 0.45, 0.5       # under v1's 0.6: calmer, the way the founder asked
HOOK_EXAGGERATION = 0.45            # the hook as calm as the rest: no put-on energy
TEMPO = 1.07                        # atempo keeps the pitch, so the voice stays the founder's
ACCENT_MIX = 0.5                    # speaker embedding: 0 = all founder, 1 = all donor
SEEDS = (7, 8, 9)
EXTRA_SEEDS = (10, 11, 12)          # tried only when the best of SEEDS is below RETRY_BELOW
RETRY_BELOW = 0.92                  # = MIN_MEAN: a chunk under the mean QA needs tries the extra seeds
MORE_SEEDS = tuple(range(13, 25))   # then, while the mean is still under MIN_MEAN, the weakest chunk gets more
MIN_LIKENESS, MIN_MEAN, MIN_FINAL = 0.85, 0.92, 0.85
FINISH = f"atempo={TEMPO},loudnorm=I=-16"


def ref_wav(path: Path):
    import wave as _wave

    import numpy as np
    with _wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return x, w.getframerate()


def _embed(model, wav_sr):
    import librosa

    wav, sr = wav_sr
    wav16 = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    return model.ve.embeds_from_wavs([wav16], sample_rate=16000, as_spk=True)


def likeness(a, b) -> float:
    """Cosine similarity of two speaker embeddings (1.0 = same voice)."""
    import numpy as np
    a, b = np.asarray(a).ravel(), np.asarray(b).ravel()
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def calls(texts: list[str]) -> list[tuple[str, float]]:
    """(text, exaggeration) per Chatterbox call: the hook (first beat) alone and livelier, then the rest grouped."""
    if not texts:
        return []
    if HOOK_EXAGGERATION == EXAGGERATION:   # v6: the hook is as calm as the rest, so it needs no call of its own
        return [(c, EXAGGERATION) for c in chunks(texts)]
    return [(texts[0], HOOK_EXAGGERATION)] + [(c, EXAGGERATION) for c in chunks(texts[1:])]


def _conditionals(model, ref: Path, accent: Path | None):
    """The founder's timbre; with `accent`, the donor's accent (speech-token prompt) and a blended speaker embedding."""
    from chatterbox.models.t3.modules.cond_enc import T3Cond

    model.prepare_conditionals(str(ref), exaggeration=EXAGGERATION)
    me = model.conds
    if accent:
        model.prepare_conditionals(str(accent), exaggeration=EXAGGERATION)
        donor = model.conds.t3
        me.t3 = T3Cond(speaker_emb=ACCENT_MIX * donor.speaker_emb + (1 - ACCENT_MIX) * me.t3.speaker_emb,
                       cond_prompt_speech_tokens=donor.cond_prompt_speech_tokens,
                       emotion_adv=donor.emotion_adv).to(device=model.device)
    model.conds = me


def weakest(scores: list[float], tried: list[int]) -> int | None:
    """The chunk to try again while the mean likeness is under MIN_MEAN: the lowest one with MORE_SEEDS left."""
    if not scores or sum(round(x, 4) for x in scores) / len(scores) >= MIN_MEAN:
        return None
    left = [i for i in range(len(scores)) if tried[i] < len(MORE_SEEDS)]
    return min(left, key=lambda i: scores[i]) if left else None


def narrate(texts: list[str], out: Path, reference: Path, cfg: float = CFG, accent: Path | None = None) -> list[float]:
    """Writes `out` and returns per-call likeness scores, with the finished narration's likeness last."""
    import torch
    import torchaudio as ta
    from chatterbox.tts import ChatterboxTTS

    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / "ref.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(reference), "-ac", "1", "-ar", "24000",
                        "-af", "highpass=f=70,loudnorm=I=-18", str(ref)], check=True)
        model = ChatterboxTTS.from_pretrained(device=device())
        _conditionals(model, ref, accent)
        parts = []
        target = _embed(model, ref_wav(ref))
        scores: list[float] = []
        def take(c: str, exaggeration: float, seed: int):
            torch.manual_seed(seed)
            w = model.generate(c, exaggeration=exaggeration, cfg_weight=cfg).cpu()
            return likeness(target, _embed(model, (w.squeeze(0).numpy(), model.sr))), w

        jobs = calls(texts)
        bests = []
        for c, exaggeration in jobs:
            takes = []
            for seed in SEEDS + EXTRA_SEEDS:
                if seed in EXTRA_SEEDS and max(t[0] for t in takes) >= RETRY_BELOW:
                    break
                takes.append(take(c, exaggeration, seed))
            best = max(takes, key=lambda t: t[0])
            bests.append(best)
            print(f"likeness {best[0]:.3f} (takes {', '.join(f'{t[0]:.3f}' for t in takes)}): {c[:40]}")
        # QA also needs the mean (MIN_MEAN): the Mac once filmed nothing because every chunk passed but the mean
        # was 0.915. Until it passes, the weakest chunk that has seeds left gets another take.
        tried = [0] * len(jobs)
        while (i := weakest([b[0] for b in bests], tried)) is not None:
            got = take(*jobs[i], MORE_SEEDS[tried[i]])
            tried[i] += 1
            print(f"mean under {MIN_MEAN}: chunk {i} take {got[0]:.3f} (best {bests[i][0]:.3f})")
            if got[0] > bests[i][0]:
                bests[i] = got
        for best in bests:
            scores.append(round(best[0], 4))
            parts += [best[1], torch.zeros(1, int(model.sr * PAUSE_S))]
        wav = Path(tmp) / "voice.wav"
        ta.save(str(wav), torch.cat(parts[:-1], dim=1), model.sr)
        shutil.copyfile(wav, out.with_suffix(".raw.wav"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af", FINISH, "-ar", "44100",
                        "-b:a", "192k", str(out)], check=True)
        done = Path(tmp) / "done.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-ac", "1", "-ar", "24000", str(done)], check=True)
        final = likeness(target, _embed(model, ref_wav(done)))
        print(f"likeness of the finished narration (tempo {TEMPO}): {final:.3f}")
    return scores + [round(final, 4)]


def record(reference: Path, scores: list[float], accent: Path | None = None) -> dict:
    """What voice.json holds: how this narration was made, for QA's lock check. `scores` is narrate()'s list:
    one per call, then the finished narration's."""
    import hashlib
    import sys
    from importlib.metadata import version

    scores, final = scores[:-1], (scores[-1] if scores else None)
    return {"version": VERSION, "chatterbox": version("chatterbox-tts"), "python": sys.version.split()[0],
            "exaggeration": EXAGGERATION, "hook_exaggeration": HOOK_EXAGGERATION, "cfg": CFG, "tempo": TEMPO,
            "pause_s": PAUSE_S, "seeds": list(SEEDS), "final_likeness": final, "accent_mix": ACCENT_MIX,
            "accent": accent.name if accent else None,
            "accent_sha256": hashlib.sha256(accent.read_bytes()).hexdigest() if accent else None,
            "reference": reference.name, "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(),
            "likeness": scores, "min": min(scores) if scores else None,
            "mean": round(sum(scores) / len(scores), 4) if scores else None}


def check(v, reference: Path, accent: Path | None = None) -> dict:
    """QA: the narration was made with the locked voice and sounds like the founder."""
    import hashlib

    name = "voice (locked clone)"
    rec = v.read("voice.json")
    if not (v.dir / "narration.voice").exists():
        return {"name": name, "ok": True, "detail": "not applicable"}
    if not rec:
        return {"name": name, "ok": False, "detail": "no voice.json: make the narration with `channelkit voice`"}
    problems = []
    if rec.get("version") != VERSION:
        problems.append(f"voice {rec.get('version')} is not {VERSION}")
    if rec.get("chatterbox") != CHATTERBOX:
        problems.append(f"Chatterbox {rec.get('chatterbox')} is not {CHATTERBOX}")
    if (rec.get("exaggeration"), rec.get("hook_exaggeration"), rec.get("cfg"), rec.get("tempo"), rec.get("pause_s")) != \
            (EXAGGERATION, HOOK_EXAGGERATION, CFG, TEMPO, PAUSE_S):
        problems.append("settings changed")
    if accent is not None and accent.exists() and \
            (rec.get("accent_sha256"), rec.get("accent_mix")) != (hashlib.sha256(accent.read_bytes()).hexdigest(), ACCENT_MIX):
        problems.append("another accent")
    if reference.exists() and rec.get("reference_sha256") != hashlib.sha256(reference.read_bytes()).hexdigest():
        problems.append("another reference recording")
    lo, mean = rec.get("min") or 0, rec.get("mean") or 0
    if lo < MIN_LIKENESS or mean < MIN_MEAN:
        problems.append(f"likeness min {lo} / mean {mean} (need {MIN_LIKENESS} / {MIN_MEAN})")
    if (rec.get("final_likeness") or 0) < MIN_FINAL:
        problems.append(f"finished narration likeness {rec.get('final_likeness')} (need {MIN_FINAL})")
    return {"name": name, "ok": not problems,
            "detail": "; ".join(problems) or f"Chatterbox {CHATTERBOX} {VERSION}, likeness min {lo}, mean {mean}, "
                                                  f"finished {rec.get('final_likeness')}"}
