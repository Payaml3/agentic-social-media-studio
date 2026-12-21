from channelkit import config, policy, shape


def test_defaults_are_the_first_brands_values():
    d = shape.DEFAULTS
    assert tuple(d["words"]) == policy.SHAPE_WORDS and d["answer_by_words"] == policy.ANSWER_BY_WORDS
    assert d["hook_beat_words"] == policy.HOOK_BEAT_WORDS and tuple(d["headline_words"]) == policy.HEADLINE_WORDS


def test_brand_values_win_and_unknown_keys_are_ignored():
    r = shape.rules({"script_rules": {"words": [60, 200], "loop": False, "typo": 1}})
    assert r["words"] == [60, 200] and r["loop"] is False and "typo" not in r and r["headline"] is True
    assert shape.rules({}) == shape.DEFAULTS and shape.rules({"script_rules": "nonsense"}) == shape.DEFAULTS


class _V:
    kind, created = "short", "2026-12-20"

    def __init__(self, tmp, script):
        import json
        self.dir = tmp
        (tmp / "script.json").write_text(json.dumps(script))
        self._s = script

    def read(self, name, default=None):
        return self._s if name == "script.json" else default


def test_a_brand_can_loosen_or_switch_off_the_check(tmp_path, monkeypatch):
    v = _V(tmp_path, {"beats": [{"text": "Step one: open the lid."}] * 3, "answer_beat": 0, "loop": False})
    assert not policy.check_script_shape(v)["ok"]
    monkeypatch.setattr(config, "load", lambda *a, **k: {"script_rules": {"enabled": False}})
    r = policy.check_script_shape(v)
    assert r["ok"] and "off for this brand" in r["detail"]
    loose = {k: False for k in ("loop", "you_opener", "contradiction_or_shock", "no_stock_line", "headline",
                                "person_story", "no_term_line", "no_question_ending")}
    monkeypatch.setattr(config, "load", lambda *a, **k: {"script_rules": {**loose, "words": [10, 20],
                                                                          "hook_beat_words": None, "answer_at": None}})
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    assert policy.HEADLINE_WORDS == tuple(shape.DEFAULTS["headline_words"])


def test_late_answer_is_the_default_and_an_early_answer_brand_can_opt_out(tmp_path, monkeypatch):
    beats = [{"text": "word " * 10}] * 10
    v = _V(tmp_path, {"beats": beats, "answer_beat": 1, "loop": True})
    assert "the answer starts at 10% of the words" in policy.check_script_shape(v)["detail"]
    monkeypatch.setattr(config, "load", lambda *a, **k: {"script_rules": {"answer_at": None, "answer_by_words": 25}})
    assert "answer starts" not in policy.check_script_shape(v)["detail"]


def test_the_mascot_gate_applies_only_to_a_brand_with_a_host(tmp_path, monkeypatch):
    beats = [{"text": "word " * 10, "scene": {"kind": "card", "text": "x"}}] * 10
    v = _V(tmp_path, {"beats": beats, "answer_beat": 6, "loop": True})
    monkeypatch.setattr(config, "load", lambda *a, **k: {"production": {"mascot": "none"}})
    assert "the mascot is in" not in policy.check_script_shape(v)["detail"]
    monkeypatch.setattr(config, "load", lambda *a, **k: {"production": {"mascot": "3d"}})
    assert "the mascot is in 0 beats" in policy.check_script_shape(v)["detail"]
    monkeypatch.setattr(config, "load", lambda *a, **k: {"production": {"mascot": "3d"},
                                                         "script_rules": {"mascot_shots": None}})
    assert "the mascot is in" not in policy.check_script_shape(v)["detail"]
