"""Script rules per brand: what QA asks of a Short's script, read from the brand's config.yaml (`script_rules:`).

Every rule defaults to the first brand's proven format (about 35 s, the payoff late, a loop, a "you" opener that
contradicts or shocks, a headline, one person's story, no "it's called" line, no question at the end). A brand loosens a rule, changes a number or switches a rule
off; `enabled: false` switches the whole check off (footage brands often do).

    script_rules:
      enabled: true
      words: [80, 105]            # spoken words in a Short (about 30-38 s at 165 a minute)
      answer_at: [0.5, 0.75]      # the answer beat starts between 50% and 75% of the words (the payoff late)
      answer_by_words: 35         # used only when answer_at is null: the answer starts within this many words
      loop: true                  # the last line leads back into the hook
      hook_beat_words: 6          # the first beat's words, so the claim lands by 1.5 s; null = off
      you_opener: true            # first line starts "If you / When you / Your / You've / You think"
      contradiction_or_shock: true
      no_stock_line: true         # no "Before you..., stop" line
      headline: true              # a 2-6 word headline with one *key* word
      headline_words: [2, 6]
      person_story: true          # one named person or role and their event, not facts about "you"
      no_term_line: true          # no "it's called..." line: say what happens and show it
      no_question_ending: true    # the last line runs into the first; no question or instruction to the viewer
      twist_by_s: 4.0             # a denial or open question spoken by 4 s; null = off
      person_by_s: 3.0            # the story's person named or given a role by 3 s; null = off
      outside_body_until_s: 3.0   # no inside-the-body shot before 3 s; null = off
      mascot_shots: [1, 3]        # a brand with a host: in 1 to 3 beats, the last one included, none before
      mascot_after_s: 6.0         #   mascot_after_s (skipped when production.mascot is none)

The check itself is engine-owned (tools/engine.py import replaces the brand repo's check_script_shape with a call
here); the helpers it uses (opener_problems, headline_problems, the patterns) still come from policy.py.
"""
from __future__ import annotations

from typing import Any

from . import config

DEFAULTS: dict[str, Any] = {
    "enabled": True, "words": [80, 105], "answer_at": [0.5, 0.75], "answer_by_words": 35, "loop": True, "hook_beat_words": 6,
    "you_opener": True, "contradiction_or_shock": True, "no_stock_line": True, "headline": True,
    "headline_words": [2, 6], "person_story": True, "no_term_line": True, "no_question_ending": True,
    "twist_by_s": 4.0, "person_by_s": 3.0, "outside_body_until_s": 3.0, "mascot_shots": [1, 3], "mascot_after_s": 6.0,
}
# The pre-render gate's messages (policy.gate_problems), by the rule that switches each off.
GATE_RULES = (("no twist by", "twist_by_s"), ("the person (", "person_by_s"), ("goes inside the body", "outside_body_until_s"),
              ("the mascot", "mascot_shots"), ("names a term", "no_term_line"), ("asks the viewer a question",
              "no_question_ending"), ("tells the viewer to do something", "no_question_ending"))
GATE_CONSTANTS = {"twist_by_s": "TWIST_BY_S", "person_by_s": "PERSON_BY_S", "outside_body_until_s": "OUTSIDE_UNTIL_S",
                  "mascot_after_s": "MASCOT_AFTER_S"}


def _gate(p: Any, script: dict[str, Any], r: dict[str, Any], has_mascot: bool) -> list[str]:
    """The pre-render gate items a script decides (policy.gate_problems), with the brand's numbers, minus the
    rules it switched off."""
    saved = {c: getattr(p, c) for c in (*GATE_CONSTANTS.values(), "MASCOT_SHOTS") if hasattr(p, c)}
    try:
        for k, c in GATE_CONSTANTS.items():
            if c in saved and r[k] is not None:
                setattr(p, c, float(r[k]))
        if "MASCOT_SHOTS" in saved and r["mascot_shots"] is not None:
            p.MASCOT_SHOTS = _pair(r["mascot_shots"], DEFAULTS["mascot_shots"])
        out = p.gate_problems(script)
    finally:
        for c, val in saved.items():
            setattr(p, c, val)
    off = {k for k in DEFAULTS if r[k] in (None, False)}
    if not has_mascot:
        off.add("mascot_shots")
    if not r["person_story"]:
        off.add("person_by_s")
    if not r["contradiction_or_shock"]:
        off.add("twist_by_s")
    return [m for m in out if not any(m.startswith(pre) or pre in m[:40] for pre, k in GATE_RULES if k in off)]


def rules(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """The brand's script rules: its `script_rules:` over the defaults."""
    try:
        cfg = cfg if cfg is not None else config.load()
    except Exception:  # noqa: BLE001 - no brand selected (a bare test): the defaults
        cfg = {}
    got = cfg.get("script_rules") if isinstance(cfg.get("script_rules"), dict) else {}
    return {**DEFAULTS, **{k: v for k, v in got.items() if k in DEFAULTS}}


def _pair(v: Any, default: list[int]) -> tuple[int, int]:
    return (int(v[0]), int(v[1])) if isinstance(v, (list, tuple)) and len(v) == 2 else tuple(default)  # type: ignore


def check(v: Any) -> dict[str, Any]:
    from . import policy as p

    name = "script shape (the brand's script rules)"
    r = rules()
    if not r["enabled"]:
        return {"name": name, "ok": True, "detail": "off for this brand (script_rules.enabled)"}
    if v.kind != "short" or str(v.created)[:10] < p.SHAPE_FROM or not (v.dir / "script.json").exists():
        return {"name": name, "ok": True, "detail": "not applicable"}
    script = v.read("script.json", {}) or {}
    beats = [b.get("text", "") for b in script.get("beats", [])]
    words = [len(p._words(t)) for t in beats]
    problems: list[str] = []
    lo, hi = _pair(r["words"], DEFAULTS["words"])
    if not lo <= sum(words) <= hi:
        problems.append(f"{sum(words)} words (need {lo}-{hi})")
    a = script.get("answer_beat")
    late = r["answer_at"] is not None and str(v.created)[:10] >= getattr(p, "LATE_ANSWER_FROM", "0") \
        and not (hasattr(p, "_uploaded") and p._uploaded(v))
    if late or r["answer_by_words"] is not None:
        if not isinstance(a, int) or not 0 <= a < len(beats):
            problems.append("no answer_beat in script.json")
        elif late:
            lo_a, hi_a = (float(x) for x in r["answer_at"])
            share = sum(words[:a]) / max(sum(words), 1)
            if not lo_a <= share <= hi_a:
                problems.append(f"the answer starts at {share:.0%} of the words (need {lo_a:.0%} to {hi_a:.0%}: build"
                                " the story and the mystery first, the payoff late)")
        elif sum(words[:a]) > int(r["answer_by_words"]):
            problems.append(f"the answer starts after {sum(words[:a])} words (need {r['answer_by_words']} or fewer)")
    if r["loop"] and script.get("loop") is not True:
        problems.append("loop is not true: the last line must lead back into the hook")
    new_enough = str(v.created)[:10] >= p.OPENER_FROM
    if r["hook_beat_words"] is not None and str(v.created)[:10] >= p.HOOK_FROM and words \
            and words[0] > int(r["hook_beat_words"]):
        problems.append(f"the first beat has {words[0]} words (need {r['hook_beat_words']} or fewer, ending on the"
                        " claim word, so the claim is spoken by 1.5 s)")
    if new_enough and beats:
        if r["you_opener"]:
            try:
                title = (v.read("video.json", {}) or {}).get("title")
            except (OSError, ValueError):
                title = None
            problems += p.opener_problems(beats[0], title)
        first = beats[0].replace("\u2019", "'")
        if r["contradiction_or_shock"] and not p.CONTRADICTION.search(first) and not p.SHOCK.search(first):
            problems.append("the first line is neither a contradiction nor a shock: deny what the viewer expects"
                            " (\"Your foot never actually falls asleep.\") or open on a gross or extreme fact"
                            " (\"Your hiccups can last 68 years.\") in the first second")
    if new_enough and r["no_stock_line"]:
        problems += [f'beat {i} uses the stock "Before you..., stop" line: put a twist from the story there instead'
                     for i, t in enumerate(beats) if p.STOCK_LINE.search(t)]
    if hasattr(p, "gate_problems"):
        if str(v.created)[:10] >= getattr(p, "GATE_FROM", "0") and not p._uploaded(v):
            try:
                cfg = config.load()
            except Exception:  # noqa: BLE001 - no brand selected (a bare test)
                cfg = {}
            mascot = str(((cfg.get("production") or {}).get("mascot")) or "none").lower()
            problems += _gate(p, script, r, mascot not in ("none", "null", "false"))
    elif beats and str(v.created)[:10] >= getattr(p, "ENDING_FROM", "0"):
        if r["no_term_line"] and hasattr(p, "TERM_LINE"):
            problems += [f'beat {i} names a term ("it\'s called..."): say what happens and show it instead'
                         for i, t in enumerate(beats) if p.TERM_LINE.search(t.replace("\u2019", "'"))]
        if r["no_question_ending"] and beats[-1].strip().endswith("?"):
            problems.append("the last line asks the viewer a question: end on a line that runs straight into the first"
                            " line, so the loop plays as one sentence")
    if str(v.created)[:10] >= p.HEADLINE_FROM:
        if r["headline"]:
            old = p.HEADLINE_WORDS
            p.HEADLINE_WORDS = _pair(r["headline_words"], DEFAULTS["headline_words"])
            try:
                problems += p.headline_problems(script.get("headline"))
                problems += [f"beat {i} {m}" for i, b in enumerate(script.get("beats", []))
                             if "headline" in b for m in p.headline_problems(b.get("headline"))]
            finally:
                p.HEADLINE_WORDS = old
        person = str(script.get("person") or "").strip()
        if r["person_story"] and (not person or person.lower() in ("you", "your")):
            problems.append("no `person` in script.json: tell one specific person's story (a name or role, and the"
                            " event), not facts about \"you\"")
    return {"name": name, "ok": not problems, "detail": "; ".join(problems) or f"{sum(words)} words, answer at beat {a}, loops"}
