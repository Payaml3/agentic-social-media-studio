"""Policy checks every video must pass before it can publish.

These are hard rules in code, not suggestions in a prompt, so no agent can talk its way past
them. They implement the plan's monetization rules: YouTube's inauthentic-content policy
(repetitive or templated videos), the AI-persona ban on sensitive advice, made-for-kids, AI
disclosure, and the cadence caps.
"""
from __future__ import annotations

import json

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from . import budget, config, film
from .video import Video, all_videos

PUBLISHED_STAGES = {"approved", "scheduled", "live"}
NUMBER = re.compile(r"\b\d[\d,.]*\s?(%|percent|million|billion|thousand|years?|km|miles|degrees)?\b", re.I)
ADVICE = re.compile(
    r"\b(you should (buy|sell|invest|take|stop taking)|invest(ing)? in|financial advice|"
    r"dosage|cure[sd]?|diagnos(e|is)|legal advice|sue (them|your)|vote for|"
    r"guaranteed (returns?|profit)|get rich)\b", re.I)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    w = _words(text)
    if len(w) < n:
        return {tuple(w)} if w else set()
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of word 3-grams, blended with title-word overlap. 0 = unrelated, 1 = same."""
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    jac = len(sa & sb) / len(sa | sb)
    wa, wb = set(_words(a)), set(_words(b))
    overlap = len(wa & wb) / max(1, min(len(wa), len(wb)))
    return round(max(jac, 0.6 * overlap if min(len(wa), len(wb)) <= 12 else jac), 3)


def video_text(v: Video) -> str:
    idea = v.read("idea.json", {}) or {}
    script = v.read("script.json", {}) or {}
    beats = " ".join(b.get("text", "") for b in script.get("beats", []))
    return " ".join([v.title, idea.get("angle", ""), beats]).strip()


def _published(exclude: str) -> list[Video]:
    return [x for x in all_videos() if x.stage in PUBLISHED_STAGES and x.id != exclude and x.kind == "long"]


def check_originality(v: Video, pool: list[Video] | None = None) -> dict[str, Any]:
    cfg = config.load()["cadence"]["hard_caps"]
    pool = _published(v.id) if pool is None else pool
    text = video_text(v)
    worst, worst_id = 0.0, None
    for other in pool:
        s = similarity(text, video_text(other))
        if s > worst:
            worst, worst_id = s, other.id
    ok = worst <= cfg["max_similarity"]
    return {"name": "originality", "ok": ok,
            "detail": f"max similarity {worst:.2f} to {worst_id}" if worst_id else "no published videos to compare"}


def check_subtopic(v: Video, pool: list[Video] | None = None, today: datetime | None = None) -> dict[str, Any]:
    days = config.load()["cadence"]["hard_caps"]["same_subtopic_days"]
    today = today or datetime.now(timezone.utc)
    pool = _published(v.id) if pool is None else pool
    if not v.subtopic or v.kind != "long":
        return {"name": "subtopic spacing", "ok": True, "detail": "not applicable"}
    for other in pool:
        if other.subtopic.lower() != v.subtopic.lower():
            continue
        when = _publish_time(other) or datetime.fromisoformat(other.created)
        if abs((today - when).days) < days:
            return {"name": "subtopic spacing", "ok": False,
                    "detail": f"{other.id} covers '{v.subtopic}' within {days} days"}
    return {"name": "subtopic spacing", "ok": True, "detail": f"no '{v.subtopic}' video within {days} days"}


def _publish_time(v: Video) -> datetime | None:
    pub = v.read("publish.json", {}) or {}
    t = pub.get("publish_at") or pub.get("published_at")
    return datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None


def count_on_day(kind: str, day: datetime) -> int:
    n = 0
    for x in all_videos():
        if x.kind != kind or x.stage not in {"scheduled", "live"}:
            continue
        t = _publish_time(x)
        if t and t.date() == day.date():
            n += 1
    return n


def check_caps(v: Video, day: datetime) -> dict[str, Any]:
    caps = config.load()["cadence"]["hard_caps"]
    limit = caps["long_per_day"] if v.kind == "long" else caps["shorts_per_day"]
    n = count_on_day(v.kind, day)
    return {"name": "daily cap", "ok": n < limit, "detail": f"{n} {v.kind} already on {day.date()} (cap {limit})"}


def check_sources(v: Video) -> dict[str, Any]:
    script = v.read("script.json", {}) or {}
    sources = v.read("sources.json", []) or []
    # Founder 2026-12-21: four scripts sat at the fact check for days on entries the fact checker had already settled:
    # claims cut from the script and illustrative story details ("20 onions and 3 PM"), which have no source to open.
    # `"kind": "cut"` (no longer in the script) and `"kind": "illustrative"` (a made-up story detail, not a claim)
    # don't need one; every other entry still needs a checked source that opens.
    unchecked = [s for s in sources if s.get("kind") not in ("cut", "illustrative")
                 and (not s.get("checked") or not s.get("url"))]
    numbered = [b for b in script.get("beats", []) if NUMBER.search(b.get("text", ""))]
    if numbered and not sources:
        return {"name": "fact check", "ok": False, "detail": f"{len(numbered)} beats state numbers but sources.json is empty"}
    if unchecked:
        return {"name": "fact check", "ok": False, "detail": f"{len(unchecked)} claims without a checked source"}
    return {"name": "fact check", "ok": True, "detail": f"{len(sources)} sourced claims"}


def check_advice(v: Video) -> dict[str, Any]:
    hits = sorted({m.group(0).lower() for m in ADVICE.finditer(video_text(v))})
    return {"name": "no sensitive advice", "ok": not hits, "detail": ", ".join(hits) or "none found"}


def check_length(v: Video) -> dict[str, Any]:
    prod = config.load()["production"]
    script = v.read("script.json", {}) or {}
    words = sum(len(_words(b.get("text", ""))) for b in script.get("beats", []))
    secs = words / prod["words_per_minute"] * 60
    lo, hi = (prod["long_minutes"][0] * 60, prod["long_minutes"][1] * 60) if v.kind == "long" else tuple(prod["short_seconds"])
    ok = lo * 0.9 <= secs <= hi * 1.1
    return {"name": "length", "ok": ok, "detail": f"about {secs / 60:.1f} min from {words} words (target {lo / 60:.1f}-{hi / 60:.1f})"}


def check_style(v: Video) -> dict[str, Any]:
    """The quality bar for AR-style Shorts (docs/quality-bar.md). Long videos and other formats pass."""
    from . import modes
    style = config.load().get("style", {})
    if v.kind != "short" or modes.current() != "ar":
        return {"name": "style (AR quality bar)", "ok": True, "detail": "not applicable"}
    q = style.get("quality", {})
    min_hook, max_words, max_real = q.get("min_hook_score", 65), q.get("max_words_per_beat", 14), q.get("max_realistic_stills", 5)
    idea = v.read("idea.json", {}) or {}
    beats = (v.read("script.json", {}) or {}).get("beats", [])
    chosen = idea.get("chosen_hook")
    score = max((h.get("score", 0) for h in idea.get("hooks", []) if not chosen or h.get("hook") == chosen), default=0)
    problems = []
    if score < min_hook:
        problems.append(f"hook score {score} < {min_hook}")
    if not beats or not all("scene" in b for b in beats):
        problems.append("a beat has no scene")
    else:
        first = beats[0]["scene"]
        if not (first.get("kind") in ("3d", "gen") or (first.get("img") and (first.get("marker") or first.get("counter")))):
            problems.append("first frame must show the real thing (photo + marker or counter, or a 3D shot of it)")
        long = [i for i, b in enumerate(beats) if len(_words(b.get("text", ""))) > max_words]
        if long:
            problems.append(f"beats {long} run over {max_words} words (split them: something must change every 1-3 s)")
    real = sum(1 for a in v.read("assets.json", []) or [] if a.get("realistic"))
    if real > max_real:
        problems.append(f"{real} realistic stills (max {max_real})")
    return {"name": "style (AR quality bar)", "ok": not problems, "detail": "; ".join(problems) or f"hook {score}, {len(beats)} scenes, {real} realistic stills"}


def check_kids() -> dict[str, Any]:
    ok = config.load()["channel"]["made_for_kids"] is False
    return {"name": "not made for kids", "ok": ok, "detail": "selfDeclaredMadeForKids=false" if ok else "config says made for kids"}


AI_SOURCES = ("higgsfield", "gpt_image", "ai_", "generated", "kling", "veo", "sora", "seedance", "flux")


def ai_media(v: Video) -> dict[str, bool]:
    """What in this video is AI-made. Visuals: any asset from an AI model (stock photos are real).
    Voice: The mascot's narration is text-to-speech unless the brand says the voice is a human recording."""
    assets = v.read("assets.json", []) or []
    visuals = any(a.get("realistic") or a.get("ai")
                  or any(k in str(a.get("source", "")).lower() for k in AI_SOURCES) for a in assets)
    beats = (v.read("script.json", {}) or {}).get("beats", [])
    visuals = visuals or any((b.get("scene") or {}).get("kind") == "gen" for b in beats)  # AI image-to-video shots
    prod = config.load().get("production", {}) or {}
    voice = str(prod.get("tts_provider", "")).lower() not in ("", "none", "human")
    return {"visuals": visuals, "voice": voice}


def disclosure_needed(v: Video) -> bool:
    """Founder 2026-12-11: label every upload that has AI visuals or an AI voice, on every platform.
    Instagram shows unlabelled realistic AI posts less often in recommendations from 2 Dec 2026."""
    used = ai_media(v)
    return used["visuals"] or used["voice"]


def check_disclosure(v: Video) -> dict[str, Any]:
    """The upload each publisher would send must carry that platform's AI label when AI was used."""
    from . import publish  # late import: publish imports policy
    used = ai_media(v)
    need = used["visuals"] or used["voice"]
    flags = publish.ai_flags(v, need)
    missing = [p for p, on in flags.items() if need and not on]
    what = ", ".join(k for k, on in used.items() if on) or "nothing AI-made"
    detail = (f"AI {what}: labelled on " + ", ".join(sorted(flags))) if need and not missing else \
             (f"AI {what}: label missing on {', '.join(missing)}" if missing else "no AI media, no label needed")
    return {"name": "AI label on every platform", "ok": not missing, "detail": detail}


def check_ai_shots(v: Video) -> dict[str, Any]:
    """Every AI shot passed the inspector (vision model + measured motion) or was replaced by the safe
    fallback; a shot with no report, or one that neither passed nor fell back, fails QA."""
    beats = (v.read("script.json", {}) or {}).get("beats", [])
    gen = [i for i, b in enumerate(beats) if b.get("scene", {}).get("kind") == "gen" and not b["scene"].get("gen", {}).get("judge_file")]
    if not gen:
        return {"name": "AI shots inspected", "ok": True, "detail": "no AI shots"}
    bad, fallbacks = [], []
    for i in gen:
        rep = v.dir / "render" / "gen" / f"b{i:02d}" / "report.json"
        r = json.loads(rep.read_text()) if rep.exists() else {}
        if r.get("fallback"):
            fallbacks.append(i)
        elif not r.get("passed"):
            bad.append(i)
    detail = f"{len(gen)} shots, {len(gen) - len(bad) - len(fallbacks)} passed, {len(fallbacks)} safe fallback"
    return {"name": "AI shots inspected", "ok": not bad, "detail": detail + (f"; not passed: beats {bad}" if bad else "")}


def kill_switch_on() -> bool:
    return config.kill_switch_file().exists() or (config.ROOT / "data" / "KILL_SWITCH").exists()


def _spoken_check(v: Video) -> dict[str, Any]:
    from . import spoken
    return spoken.check(v)


def _voice_check(v: Video) -> dict[str, Any]:
    from . import voiceclone
    prod = config.load().get("production", {})
    if prod.get("tts_provider") != "clone":
        return {"name": "voice (locked clone)", "ok": True, "detail": "not applicable"}
    return voiceclone.check(v, config.ROOT / prod["tts_voice_id"],
                            config.ROOT / prod["tts_accent"] if prod.get("tts_accent") else None)


# Retention rules (founder 2026-12-15, from the farts Short: 58% swiped away, average view 0:19 of 0:40).
# Scripts made from this date on: about 35 s, the answer early, and a last line that loops into the hook.
SHAPE_FROM = "2026-12-16"
SHAPE_WORDS = (80, 105)      # about 30-38 s of narration at 165 words a minute (no end card since 2026-12-16)
ANSWER_BY_WORDS = 35         # the answer starts within about 12 s (scripts before LATE_ANSWER_FROM)
# Founder 2026-12-20 (average % viewed 70%+ as the goal): the answer within 12 s let curiosity end a third of the way
# in, and the retention graph fell to 35-67% by the middle; the winners hold the payoff until late. Scripts not yet
# published from this date: the answer beat starts between 50% and 75% of the words.
LATE_ANSWER_FROM = "2026-12-18"
LATE_ANSWER = (0.50, 0.75)
HOOK_FROM = "2026-12-17"     # scripts from this day: the first beat is short enough for the hook gate
HOOK_BEAT_WORDS = 6          # the pre-render gate wants the concrete claim spoken by 1.5 s: about 5-6 words
# Founder 2026-12-17, from the 1M-view sample reel: a fixed headline at the top of the frame from frame 0 with one
# coloured key word, and a story about one specific person and event. Scripts from this day carry both.
HEADLINE_FROM = "2026-12-18"
HEADLINE_WORDS = (2, 6)
# The Mac's pre-render gate (docs/explainer-3d-brief.md: you_opener, strangest_claim_first; founder 2026-12-18) stopped
# four Shorts on 18 December whose first line restated the title ("Ice cream can hurt your head."). Checked here too,
# so the Mac skips such a script (next-film) instead of spending a run on it, and the scriptwriter sees why.
OPENER_FROM = SHAPE_FROM   # every script not yet filmed: the Mac gate judges by film date, not script date
OPENERS = ("if you ", "when you ", "your ", "you've ", "you think ", "you ")
# Founder 2026-12-19, from the burp Short (27% stayed): "Before you blame the soda, stop. Why?" was in every queued
# script, word for word in shape. It scored well in hookscore (before, stop, why, "?") but viewers had heard it in the
# last four Shorts. A twist from the story goes in its place.
STOCK_LINE = re.compile(r"\bbefore you\b[^.?!]*,\s*stop\b", re.I)
# Founder 2026-12-19, from the million-view Shorts ("IT'S NOT GARLIC"): the first line denies what the viewer
# expects, in the first second. A denial word, or the "You think X?" shape that the next line knocks down.
CONTRADICTION = re.compile(r"\b(not|no|never|nothing|nobody|none|isn't|aren't|wasn't|doesn't|don't|didn't|can't|won't"
                           r"|lying|lies|wrong|myth|fake|faking)\b|^\s*you think\b", re.I)
# Founder 2026-12-19 (later): "contradiction or shock". A shock opening passes too: an extreme number ("Your hiccups
# can last 68 years.") or a gross or alarming word ("Your pillow is full of mites.").
SHOCK = re.compile(r"\d|\b(stinks?|reeks?|rot\w*|poop|pee|vomit|puke|blood\w*|mites?|worms?|maggots?|bacteria|germs?"
                   r"|mold|mould|pus|snot|toxic|poison\w*|acid|explod\w*|burst\w*|dies|die|dead|deadly|kills?|melts?"
                   r"|paraly\w*|choke\w*|bleed\w*|million|billion|thousands?)\b", re.I)
# Founder 2026-12-20 (average % viewed as the goal): the hardest falls came on a line that names a term ("It's called
# the photic sneeze reflex.") and on last lines that ask the viewer something ("What's the worst thing you've ever
# broken?"). No "it's called" line, and the last line loops instead of asking (gate_problems, every unfilmed script).
TERM_LINE = re.compile(r"\b(it's|it is|that's|this is) called\b|\b(is|are) known as\b|\bscientists call\b", re.I)
# Founder 2026-12-21 ("align the system, the rules and the workflow"): the Mac's pre-render gate stopped six Shorts
# twice each on items a script alone decides (brain freeze, yawns, knuckles, name in a noisy room, plane window),
# while the cloud's checks passed them, so the Mac gave up on all six and filmed nothing. The gate items below are
# checked here from the script, for every script not yet uploaded (the gate judges by film date), so a script the
# Mac would stop on never reaches it and the scriptwriter sees why first. Times come from the locked voice's pace.
GATE_FROM = SHAPE_FROM
WORDS_PER_S = 2.8            # the locked clone: 92 words in 32.75 s (yawns take, 2026-12-21)
TWIST_BY_S = 4.0             # you_opener: the twist lands by 4 s
PERSON_BY_S = 3.0            # person_by_3s: the story's person named or given a role by 3 s
OUTSIDE_UNTIL_S = 3.0        # no_inside_body_before_3s
MASCOT_AFTER_S = 6.0            # sig_after_6s
MASCOT_SHOTS = (1, 3)           # "the mascot, the narrator": 2 or 3 shots, never more than 3; one of them the last
# A shot that goes inside the body: organs, cells, a cut-away, a camera diving through the skin.
INSIDE_BODY = re.compile(r"\b(inside|cut-?away|cross-section|x-ray|anatom\w*|cells?|dna|organs?|see-through|"
                         r"skull|nerves?|blood vessels?|brain|synovial|cochlea|eardrum|palate|through (?:the|his|her|"
                         r"their) skin|into (?:the|his|her|their) (?:mouth|ear|leg|head|knuckle|body|eye))\b", re.IGNORECASE)
# loop_lands: the last line runs into the first, never an instruction to the viewer ("Next time..., remember:").
INSTRUCTION_END = re.compile(r"\b(remember|next time|try|skip|comment|subscribe|follow|tell me|ask)\b", re.IGNORECASE)
_ROLE_SKIP = {"a", "an", "the", "one", "this", "that"}


def _person_word(person: str) -> str:
    """The word a viewer hears for the story's person: the first name ("Donald Unger, who...") or the role noun
    ("a night-shift nurse who..." gives "nurse")."""
    head = re.split(r",| who | whose | that |\(", person, maxsplit=1)[0]
    words = re.findall(r"[A-Za-z][\w'-]*", head)
    if not words:
        return ""
    if words[0].lower() in _ROLE_SKIP:
        return words[-1].lower()
    return words[0].lower()


def opener_shape(first: str) -> str:
    """Which second-person opener a first line uses ("if you", "when you", "your", "you've", "you think", "you")."""
    line = " ".join(_words(first.replace("\u2019", "'"))) + " "
    return next((o.strip() for o in OPENERS if line.startswith(o)), "")


def _spoken(word: str) -> float:
    """How many spoken words a written word takes: "1953" is said "nineteen fifty-three" (the noisy-room Short
    named its person at 4.35 s, not 2.5, because "1953," took 1.8 s)."""
    digits = re.sub(r"\D", "", word)
    return 1.0 if len(digits) < 3 else 3.0


def gate_problems(script: dict) -> list[str]:
    """The pre-render gate items a script decides: twist by 4 s, person by 3 s, no inside-the-body shot before 3 s,
    the mascot in 1 to 3 beats, none before 6 s and the last beat its, no term lines, and a last line that loops."""
    beats = script.get("beats", [])
    if not beats:
        return []
    texts = [str(b.get("text", "")).replace("\u2019", "'") for b in beats]
    counts = [sum(_spoken(w) for w in t.split()) for t in texts]
    starts = [sum(counts[:i]) / WORDS_PER_S for i in range(len(beats))]
    ends = [sum(counts[:i + 1]) / WORDS_PER_S for i in range(len(beats))]
    out = []
    if not any(CONTRADICTION.search(t) or "?" in t for t, e in zip(texts, ends) if e <= TWIST_BY_S + 0.01):
        out.append(f"no twist by {TWIST_BY_S:g} s: a denial (\"It isn't even cold.\") or an open question must be"
                   f" spoken in the first {round(TWIST_BY_S * WORDS_PER_S)} words")
    who = _person_word(str(script.get("person") or ""))
    said, early = 0.0, []
    for w in " ".join(texts).split():
        said += _spoken(w)
        if said > PERSON_BY_S * WORDS_PER_S + 0.5:
            break
        early.append(w.lower())
    if who and not re.search(rf"\b{re.escape(who)}", " ".join(early)):
        out.append(f"the person (\"{who}\") is not named by {PERSON_BY_S:g} s: name them or give their role in the"
                   f" first {round(PERSON_BY_S * WORDS_PER_S)} words")
    for i, b in enumerate(beats):
        shot = str((b.get("scene") or {}).get("shot", ""))
        if starts[i] < OUTSIDE_UNTIL_S and INSIDE_BODY.search(shot):
            out.append(f"beat {i} goes inside the body before {OUTSIDE_UNTIL_S:g} s: show the outside, the person or"
                       " the body part as the viewer sees it")
    host = [i for i, b in enumerate(beats) if str((b.get("scene") or {}).get("mascot", "none")).lower() not in ("", "none")]
    if any("scene" in b for b in beats) and not MASCOT_SHOTS[0] <= len(host) <= MASCOT_SHOTS[1]:
        out.append(f"the mascot is in {len(host)} beats (need {MASCOT_SHOTS[0]} to {MASCOT_SHOTS[1]}; the film fails with more than 3)")
    if host and host[-1] != len(beats) - 1:
        out.append("the mascot is not in the last beat")
    out += [f"the mascot in beat {i} starts before {MASCOT_AFTER_S:g} s" for i in host if starts[i] < MASCOT_AFTER_S]
    out += [f'beat {i} names a term ("it\'s called..."): say what happens and show it instead'
            for i, t in enumerate(texts) if TERM_LINE.search(t)]
    last = texts[-1].strip()
    if last.endswith("?"):
        out.append("the last line asks the viewer a question: end on a line that runs straight into the first"
                   " line, so the loop plays as one sentence")
    elif INSTRUCTION_END.search(last):
        out.append("the last line tells the viewer to do something (remember, next time, ask...): end on a line"
                   " that runs straight into the first line instead")
    return out


_TITLE_STOP = set("a an the is are was of in on at to for and or why what how does do did can you your it its that this".split())


def opener_problems(first: str, title: str | None) -> list[str]:
    """The first spoken line: second person ("If you...", "When you...", "Your...", "You've...", "You think...")
    and more than the title said again (two new words, or a number)."""
    out = []
    line = " ".join(_words(first)) + " "
    if not line.startswith(OPENERS):
        out.append('the first line is not a "you" opener (start with If you / When you / Your / You\'ve / You think)')
    if title:
        stem = lambda w: w[:-1] if w.endswith("s") and len(w) > 3 else w   # noqa: E731
        seen = {stem(w) for w in _words(title)} | _TITLE_STOP
        new = [w for w in _words(first) if stem(w) not in seen]
        if len(new) < 2 and not any(c.isdigit() for c in first):
            out.append("the first line restates the title: open on the film's strangest true claim instead")
    return out


def headline_problems(text: object) -> list[str]:
    """The top-of-frame headline: 2 to 6 words, exactly one key word marked *like this* (shown in colour)."""
    if not isinstance(text, str) or not text.strip():
        return ["no headline in script.json (2 to 6 words at the top of the frame, one *key* word)"]
    problems = []
    n = len(_words(text))
    if not HEADLINE_WORDS[0] <= n <= HEADLINE_WORDS[1]:
        problems.append(f"headline has {n} words (need {HEADLINE_WORDS[0]}-{HEADLINE_WORDS[1]})")
    if len(re.findall(r"\*[^*]+\*", text)) != 1:
        problems.append("headline needs exactly one *key* word (shown in colour)")
    return problems


def _uploaded(v: Video) -> bool:
    """Already uploaded (publish.json has a YouTube id): a rule added later doesn't fail it."""
    try:
        return bool((v.read("publish.json", {}) or {}).get("youtube_id"))
    except (OSError, ValueError):
        return False


def check_script_shape(v: Video) -> dict[str, Any]:
    """A new Short's script against the brand's script rules (config.yaml script_rules:, channelkit/shape.py)."""
    from . import shape
    return shape.check(v)


def qa(v: Video, day: datetime | None = None) -> dict[str, Any]:
    day = day or datetime.now(timezone.utc) + timedelta(days=1)
    checks = [check_kids(), check_length(v), check_script_shape(v), check_sources(v), check_advice(v), check_style(v),
              check_originality(v), check_subtopic(v, today=day), check_caps(v, day),
              budget.check_video(v.id, v.kind), check_disclosure(v), check_ai_shots(v), film.check(v), _voice_check(v), _spoken_check(v)]
    from . import modes
    mode = modes.current()   # brands in the ar, cards and film3d modes keep exactly the checks above
    if mode == "motion2d":
        from . import motion2d
        checks.append(motion2d.check(v))
    elif mode == "footage_edit":   # no script to time: the edit's own length replaces the word-count estimate
        from . import footage
        checks = [c for c in checks if c["name"] != "length"] + [footage.check(v)]
    result = {"passed": all(c["ok"] for c in checks), "checks": checks,
              "contains_synthetic_media": disclosure_needed(v), "ai_media": ai_media(v), "checked_at": datetime.now(timezone.utc).isoformat()}
    v.write("qa.json", result)
    return result


def publish_decision(v: Video) -> tuple[bool, str]:
    """Can the publisher upload this video now? Applies the brand's mode: Shorts auto, long needs approval."""
    if kill_switch_on():
        return False, "kill switch is on"
    if (v.dir / "hold.json").exists():
        return False, "held for the founder's review (hold.json)"
    q = v.read("qa.json", {}) or {}
    if not q.get("passed"):
        return False, "QA has not passed"
    from . import spoken
    same, why = spoken.matches_script(v)
    if same is False:   # founder 2026-12-19: the script changed after the film was made; film it again
        return False, why
    mode = config.load()["publishing"]["shorts" if v.kind == "short" else "long"]
    if mode == "auto_after_qa":
        return True, "QA passed; this kind publishes automatically"
    if v.stage == "approved":
        return True, f"approved by {config.owner()}"
    return False, f"waiting for {config.owner()}'s approval"
