import json
from pathlib import Path

import pytest

from channelkit import film


@pytest.fixture(autouse=True)
def _no_dated_items(monkeypatch):
    """Items that become required on a date (film.PRE_REQUIRED) are tested on their own below; the other tests
    must not start failing when that date passes."""
    monkeypatch.setattr(film, "PRE_REQUIRED", {})


_REAL_REQUIRED = dict(film.PRE_REQUIRED)   # read before the autouse fixture empties it


class V:
    def __init__(self, d: Path):
        self.dir = d

    def read(self, name, default=None):
        p = self.dir / name
        return json.loads(p.read_text()) if p.exists() else default


def test_film_check_only_for_3d_films(tmp_path):
    assert film.check(V(tmp_path))["detail"] == "not applicable"


def test_film_check_needs_sig_music_and_no_end_card(tmp_path):
    (tmp_path / "render" / "3d-film").mkdir(parents=True)
    res = film.check(V(tmp_path))
    assert not res["ok"] and "the mascot is in no scene" in res["detail"] and "no music bed" in res["detail"]
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": True, "end_card": False}))
    (tmp_path / "music.json").write_text(json.dumps({"file": "music.wav"}))
    assert "pre-render" in film.check(V(tmp_path))["detail"]
    (tmp_path / "render" / "3d-film" / "qc").mkdir()
    pre = tmp_path / "render" / "3d-film" / "qc" / "prerender.json"
    pre.write_text(json.dumps({"hook": {"score": 8}, "voice_locked": True}))
    assert "hook 8/10" in film.check(V(tmp_path))["detail"]
    pre.write_text(json.dumps({"hook": {"score": 9}, "voice_locked": True, "camera_pace": False}))
    assert "camera_pace" in film.check(V(tmp_path))["detail"]
    pre.write_text(json.dumps({"hook": {"score": 9}, "voice_locked": True}))
    assert "no render check on the plate" in film.check(V(tmp_path))["detail"]
    qc = tmp_path / "render" / "3d-film" / "qc"
    clean = {"flags": [], "notes": []}
    (qc / "report-plate.json").write_text(json.dumps(clean))
    for p in ("youtube", "tiktok", "instagram"):
        (qc / f"report-final-{p}.json").write_text(json.dumps(clean))
    assert film.check(V(tmp_path))["ok"]
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": False, "end_card": True}))
    detail = film.check(V(tmp_path))["detail"]
    assert "never talks" in detail and "end card" in detail
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 6, "talks": True, "end_card": False}))
    assert "the mascot is in 6 scenes" in film.check(V(tmp_path))["detail"]


def test_film_check_reads_the_render_check_reports(tmp_path):
    qc = tmp_path / "render" / "3d-film" / "qc"
    qc.mkdir(parents=True)
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": True, "end_card": False}))
    (tmp_path / "music.json").write_text(json.dumps({"file": "music.wav"}))
    pre = qc / "prerender.json"
    pre.write_text(json.dumps({"hook": {"score": 9}, "profile": "sharp", "voice_locked": True}))
    (qc / "report-plate.json").write_text(json.dumps({"flags": []}))
    assert "no render check on the final videos" in film.check(V(tmp_path))["detail"]
    (qc / "report-final-youtube.json").write_text(json.dumps({"flags": [{"kind": "jump", "time": 3.2}]}))
    assert "flags on the youtube: jump" in film.check(V(tmp_path))["detail"]
    (qc / "report-final-youtube.json").write_text(json.dumps({"flags": [{"kind": "sharpness"}]}))
    assert "sharpness" in film.check(V(tmp_path))["detail"]
    pre.write_text(json.dumps({"hook": {"score": 9}, "profile": "standard", "voice_locked": True}))
    assert film.check(V(tmp_path))["ok"]   # a soft picture is accepted only in the standard profile


def test_hold_blocks_publishing(tmp_path, monkeypatch):
    from channelkit import policy

    class H(V):
        def read(self, name, default=None):
            return {"passed": True} if name == "qa.json" else default
    (tmp_path / "hold.json").write_text("{}")
    monkeypatch.setattr(policy, "kill_switch_on", lambda: False)
    ok, why = policy.publish_decision(H(tmp_path))
    assert not ok and "review" in why


def test_voice_lock(tmp_path):
    from channelkit import voiceclone as vc
    ref = tmp_path / "ref.m4a"; ref.write_bytes(b"me")
    v = V(tmp_path)
    assert vc.check(v, ref)["detail"] == "not applicable"
    (tmp_path / "narration.voice").write_text("x")
    assert not vc.check(v, ref)["ok"]
    good = {"version": vc.VERSION, "chatterbox": vc.CHATTERBOX, "exaggeration": vc.EXAGGERATION, "cfg": vc.CFG,
            "hook_exaggeration": vc.HOOK_EXAGGERATION, "tempo": vc.TEMPO, "pause_s": vc.PAUSE_S, "final_likeness": 0.9,
            "reference_sha256": __import__("hashlib").sha256(b"me").hexdigest(), "min": 0.88, "mean": 0.94}
    (tmp_path / "voice.json").write_text(json.dumps(good))
    assert vc.check(v, ref)["ok"]
    (tmp_path / "voice.json").write_text(json.dumps({**good, "chatterbox": "0.1.3"}))
    assert "Chatterbox" in vc.check(v, ref)["detail"]
    (tmp_path / "voice.json").write_text(json.dumps({**good, "min": 0.8}))
    assert "likeness" in vc.check(v, ref)["detail"]
    (tmp_path / "voice.json").write_text(json.dumps({**good, "final_likeness": 0.8}))
    assert "finished narration" in vc.check(v, ref)["detail"]
    (tmp_path / "voice.json").write_text(json.dumps({**good, "tempo": 1.0}))
    assert "settings changed" in vc.check(v, ref)["detail"]
    acc = tmp_path / "accent.flac"; acc.write_bytes(b"us")
    assert "another accent" in vc.check(v, ref, acc)["detail"]
    with_accent = {**good, "accent_mix": vc.ACCENT_MIX, "accent_sha256": __import__("hashlib").sha256(b"us").hexdigest()}
    (tmp_path / "voice.json").write_text(json.dumps(with_accent))
    assert vc.check(v, ref, acc)["ok"]


def test_voice_calls_are_long_enough_to_sound_like_the_founder(monkeypatch):
    from channelkit import voiceclone as vc
    c = vc.calls(["Hook line here.", "Second beat.", "Third beat."])
    assert c == [("Hook line here. Second beat. Third beat.", vc.EXAGGERATION)]   # v6: calm hook, no own call
    monkeypatch.setattr(vc, "HOOK_EXAGGERATION", vc.EXAGGERATION + 0.2)
    c = vc.calls(["Hook line here.", "Second beat.", "Third beat."])
    assert c[0] == ("Hook line here.", vc.HOOK_EXAGGERATION) and "Second beat." in c[1][0]
    assert vc.calls([]) == []


def test_film_check_takes_reports_beside_prerender_and_notes(tmp_path):
    import json
    from channelkit import film
    class V:
        def __init__(s, d): s.dir = d
        def read(s, n, default=None):
            p = s.dir / n
            return json.loads(p.read_text()) if p.exists() else default
    d = tmp_path / "render" / "3d-film"; d.mkdir(parents=True)
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": True, "end_card": False}))
    (tmp_path / "music.json").write_text("{}")
    (tmp_path / "music.json").write_text(json.dumps({"ok": True}))
    (d / "prerender.json").write_text(json.dumps({"hook": {"score": 10}, "profile": "sharp", "voice_locked": True,
                                                  "notes": {"shots": 15}}))
    for n in ("plate", "final-youtube", "final-tiktok", "final-instagram"):
        (d / f"report-{n}.json").write_text(json.dumps({"flags": []}))
    r = film.check(V(tmp_path))
    assert r["ok"], r["detail"]


def test_film_check_takes_evidence_and_reports_beside_an_existing_qc_dir(tmp_path):
    # The sneeze film (2026-12-16): qc/ existed on the Mac, the reports came back beside prerender.json,
    # and prerender.json carried an "evidence" dict. A clean film; QA failed it on those two points.
    import json
    from channelkit import film
    class V:
        def __init__(s, d): s.dir = d
        def read(s, n, default=None):
            p = s.dir / n
            return json.loads(p.read_text()) if p.exists() else default
    d = tmp_path / "render" / "3d-film"; (d / "qc").mkdir(parents=True)
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": True, "end_card": False}))
    (tmp_path / "music.json").write_text(json.dumps({"ok": True}))
    pre = {"hook": {"score": 10}, "profile": "sharp", "voice_locked": True, "evidence": {"shots": 15}}
    (d / "prerender.json").write_text(json.dumps(pre))
    for n in ("plate", "final-youtube", "final-tiktok", "final-instagram"):
        (d / f"report-{n}.json").write_text(json.dumps({"flags": []}))
    r = film.check(V(tmp_path))
    assert r["ok"], r["detail"]
    (d / "prerender.json").write_text(json.dumps({**pre, "music_ready": False}))
    r = film.check(V(tmp_path))
    assert not r["ok"] and "music_ready" in r["detail"]


def test_film_check_fails_a_mac_script_with_no_film(tmp_path):
    # The ears film (2026-12-16) stopped mid-render; QA called the 3D check "not applicable" and passed it.
    import json
    from channelkit import film
    class V:
        def __init__(s, d): s.dir = d
        def read(s, n, default=None):
            p = s.dir / n
            return json.loads(p.read_text()) if p.exists() else default
    (tmp_path / "script.json").write_text(json.dumps({"renderer": "explainer-3d on the Mac (docs/explainer-3d-brief.md)"}))
    assert not film.check(V(tmp_path))["ok"]
    (tmp_path / "script.json").write_text(json.dumps({"renderer": "ar"}))
    assert film.check(V(tmp_path))["ok"]


def test_film_check_takes_music_ready_when_a_retry_has_no_music_json(tmp_path):
    import json
    from channelkit import film
    class V:
        def __init__(s, d): s.dir = d
        def read(s, n, default=None):
            p = s.dir / n
            return json.loads(p.read_text()) if p.exists() else default
    d = tmp_path / "render" / "3d-film"; d.mkdir(parents=True)
    (tmp_path / "mascot.json").write_text(json.dumps({"scenes_with_mascot": 3, "talks": True, "end_card": False}))
    for n in ("plate", "final-youtube"):
        (d / f"report-{n}.json").write_text(json.dumps({"flags": []}))
    (d / "prerender.json").write_text(json.dumps({"hook": {"score": 10}, "music_ready": True}))
    assert film.check(V(tmp_path))["ok"]
    (d / "prerender.json").write_text(json.dumps({"hook": {"score": 10}, "music_ready": False}))
    assert "no music bed" in film.check(V(tmp_path))["detail"]


def test_text_legible_is_required_from_its_date(monkeypatch):
    # founder 2026-12-17: the text in the films was hard to read on a phone. Renders started on the old brief
    # are not failed for the new item; films from 2026-12-19 on must carry it, and true.
    monkeypatch.setattr(film, "PRE_REQUIRED", {"text_legible": "2026-12-19"})
    pre = {"hook": {"score": 9}, "voice_locked": True}
    assert film._pre_items_not_true(pre, today="2026-12-18") == []
    assert film._pre_items_not_true(pre, today="2026-12-19") == ["text_legible (missing)"]
    assert film._pre_items_not_true({**pre, "text_legible": False}, today="2026-12-19") == ["text_legible"]
    assert film._pre_items_not_true({**pre, "text_legible": True}, today="2026-12-19") == []


def test_hook_items_required_by_date(monkeypatch):
    # founder 2026-12-17: target 80% (next step 65%) stayed to watch; every rule applies from the next film
    monkeypatch.setattr(film, "PRE_REQUIRED", _REAL_REQUIRED)
    pre = {"hook": {"score": 9}}
    assert film._pre_items_not_true(pre, today="2026-12-17") == ["first_frame_readable (missing)"]
    pre["first_frame_readable"] = True
    assert film._pre_items_not_true(pre, today="2026-12-18") == []
    assert film._pre_items_not_true(pre, today="2026-12-19") == [
        "text_legible (missing)", "strangest_claim_first (missing)",
        "you_opener (missing)", "person_first_frame (missing)", "shot_pace (missing)"]
    ok = {**pre, "text_legible": True, "strangest_claim_first": True,
          "you_opener": True, "person_first_frame": True, "shot_pace": True}
    assert film._pre_items_not_true(ok, today="2026-12-19") == []
    assert film._pre_items_not_true(ok, today="2026-12-20") == [
        "headline_open_loop (missing)", "headline_changes (missing)", "person_by_3s (missing)"]
    ok.update(headline_open_loop=True, headline_changes=True, person_by_3s=True)
    assert film._pre_items_not_true(ok, today="2026-12-20") == []
    # the founder 2026-12-20: retention is the main goal; the three opening checks are required from the 22nd
    assert film._pre_items_not_true(ok, today="2026-12-22") == [
        "experience_first_line (missing)", "no_inside_body_before_3s (missing)", "fits_every_viewer (missing)",
        "plain_words (missing)", "loop_lands (missing)", "people_mpfb (missing)", "places_readable (missing)"]
    ok.update(experience_first_line=True, no_inside_body_before_3s=True, fits_every_viewer=True,
              plain_words=True, loop_lands=True, people_mpfb=True, places_readable=True)
    assert film._pre_items_not_true(ok, today="2026-12-22") == []
