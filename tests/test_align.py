from channelkit.align import guess_phones, number_words, spoken


def test_spoken_numbers_and_symbols():
    assert spoken("16%") == ["sixteen", "percent"]
    assert spoken("7x") == ["seven", "times"]
    assert spoken("Don't,") == ["don't"]
    assert spoken("1,250") == ["one", "thousand", "two", "hundred", "fifty"]
    assert spoken("—") == []


def test_number_words():
    assert number_words(42) == ["forty", "two"]
    assert number_words(300) == ["three", "hundred"]


def test_guess_phones_gives_something_for_any_word():
    assert guess_phones("tapetum").split()[0] == "T"
    assert guess_phones("xyz")


def test_voiceclone_chunks_keep_beats_whole():
    from channelkit.voiceclone import chunks
    beats = ["One two three.", "Four five six seven.", "", "Eight nine."]
    assert chunks(beats, limit=5) == ["One two three.", "Four five six seven. Eight nine."]  # short tail merged
    assert chunks(beats, limit=20) == ["One two three. Four five six seven. Eight nine."]
    assert all(c.strip() for c in chunks(beats))


def test_voice_retries_the_weakest_chunk_until_the_mean_passes():
    from channelkit.voiceclone import MIN_MEAN, MORE_SEEDS, weakest
    # every chunk above the minimum, mean 0.915 under the 0.92 QA needs (the farts Short, 2026-12-15)
    scores = [0.93, 0.9008, 0.92, 0.91]
    assert weakest(scores, [0, 0, 0, 0]) == 1
    assert weakest(scores, [0, len(MORE_SEEDS), 0, 0]) == 3, "a chunk with no seeds left is skipped"
    assert weakest([MIN_MEAN] * 4, [0] * 4) is None
    assert weakest(scores, [len(MORE_SEEDS)] * 4) is None


def test_the_mac_films_the_best_hook_first_and_a_failed_film_goes_to_the_back(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace
    from channelkit import cli
    monkeypatch.setattr(cli, "_hook_score", lambda v: v.hook)
    a, b, c = (SimpleNamespace(id=i, hook=h) for i, h in (("a", 84), ("b", 93), ("c", 85)))
    assert cli._film_order([a, b, c], None) == ["b", "c", "a"]
    (tmp_path / "b").touch()
    assert cli._film_order([a, b, c], tmp_path) == ["c", "a", "b"]
    (tmp_path / "c").touch()
    os.utime(tmp_path / "b", (1, 1))  # b failed longest ago: retried first once every Short has failed
    assert cli._film_order([b, c], tmp_path) == ["b", "c"]


def test_a_fixed_script_is_not_sent_to_the_back_for_an_old_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from channelkit import cli
    monkeypatch.setattr(cli, "_hook_score", lambda v: v.hook)
    for i in ("a", "b"):
        (tmp_path / "v" / i).mkdir(parents=True)
        (tmp_path / "v" / i / "script.json").write_text("{}")
    a, b = (SimpleNamespace(id=i, hook=h, dir=tmp_path / "v" / i) for i, h in (("a", 90), ("b", 82)))
    (tmp_path / "a").write_text(f"{cli._script_hash(a)} 2")
    assert cli._film_order([a, b], tmp_path) == ["b", "a"], "the same script failed: to the back"
    (tmp_path / "v" / "a" / "script.json").write_text('{"fixed": 1}')
    assert cli._film_order([a, b], tmp_path) == ["a", "b"], "the script changed: best hook first again"


def test_scripts_under_the_new_rules_are_filmed_first():
    from types import SimpleNamespace
    from channelkit import cli
    old = SimpleNamespace(id="old", hook=95, created="2026-12-15T18:00:00")
    new = SimpleNamespace(id="new", hook=82, created="2026-12-16T01:00:00")
    cli_hook = cli._hook_score
    try:
        cli._hook_score = lambda v: v.hook
        assert cli._film_order([old, new], None) == ["new", "old"]
    finally:
        cli._hook_score = cli_hook


def test_the_cover_title_is_the_question_in_big_type():
    from channelkit.cover import title_for
    assert title_for("Why do farts smell when most of the gas doesn't?") == "WHY DO FARTS SMELL?"
    assert title_for("What happens when you break a bone?") == "WHAT HAPPENS WHEN YOU BREAK A BONE?"
    assert title_for("Why does every QR code have 3 squares?") == "WHY DOES EVERY QR CODE HAVE 3 SQUARES?"
    assert title_for("anything", "Farts: the 1%") == "FARTS: THE 1%"


def test_new_short_scripts_are_short_answer_early_and_loop(tmp_path):
    import json
    from types import SimpleNamespace
    from channelkit import policy
    d = tmp_path
    beats = ["Your fart never smells, mostly."] + ["word " * 10] * 9   # 5 + 90 words
    (d / "script.json").write_text(json.dumps({"beats": [{"text": t} for t in beats], "answer_beat": 2, "loop": True}))
    v = SimpleNamespace(kind="short", created="2026-12-16T09:00:00+00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()) if (d / n).exists() else default)
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)
    (d / "script.json").write_text(json.dumps({"beats": [{"text": t} for t in beats], "answer_beat": 6}))
    detail = policy.check_script_shape(v)["detail"]
    assert "answer starts after 55 words" in detail and "loop is not true" in detail
    v.created = "2026-12-14T09:00:00+00:00"   # scripts already in the queue keep the old rules
    assert policy.check_script_shape(v)["detail"] == "not applicable"


def test_youtube_auth_asks_for_analytics():
    from urllib.parse import parse_qs, urlparse

    from channelkit import youtube_auth as ya
    q = parse_qs(urlparse(ya.auth_url("cid", "st")).query)
    scopes = q["scope"][0].split()
    assert "https://www.googleapis.com/auth/yt-analytics.readonly" in scopes
    assert "https://www.googleapis.com/auth/youtube.upload" in scopes
    assert q["access_type"] == ["offline"] and q["prompt"] == ["consent"]
    assert ya.missing_scopes(" ".join(ya.ALL_SCOPES)) == []
    assert ya.missing_scopes("https://www.googleapis.com/auth/youtube.upload") != []


def test_youtube_auth_prints_token(monkeypatch):
    from channelkit import youtube_auth as ya
    monkeypatch.setattr(ya, "exchange_code", lambda *a: {"refresh_token": "RT", "scope": " ".join(ya.ALL_SCOPES)})
    monkeypatch.setattr(ya.webbrowser, "open", lambda u: None)
    said = []
    out = ya.sign_in(ask=lambda p: "cid", ask_secret=lambda p: "sec", say=said.append, wait=lambda s: "code")
    assert out["missing"] == [] and any("YT_REFRESH_TOKEN = RT" in s for s in said)


def test_next_film_skips_a_script_that_would_fail_qa(monkeypatch):
    from types import SimpleNamespace
    from channelkit import cli, policy
    ok = {"ok": True, "name": "n", "detail": ""}
    monkeypatch.setattr(policy, "check_script_shape", lambda v: ok)
    monkeypatch.setattr(policy, "check_sources", lambda v: ok)
    monkeypatch.setattr(policy, "check_style", lambda v: {"ok": False, "name": "style", "detail": "beats [0] run over 14 words"})
    assert cli._script_problems(SimpleNamespace(id="x")) == ["style: beats [0] run over 14 words"]
    monkeypatch.setattr(policy, "check_style", lambda v: ok)
    assert cli._script_problems(SimpleNamespace(id="x")) == []


def test_the_mac_stops_trying_a_script_after_two_failures_until_it_changes(tmp_path, capsys):
    from types import SimpleNamespace
    from channelkit import cli
    d = tmp_path / "v"; d.mkdir(); (d / "script.json").write_text('{"beats": []}')
    v = SimpleNamespace(id="v", dir=d)
    fd = tmp_path / "failed"; fd.mkdir()
    assert not cli._given_up(v, fd)
    (fd / "v").write_text(f"{cli._script_hash(v)} 1\n")
    assert not cli._given_up(v, fd)
    (fd / "v").write_text(f"{cli._script_hash(v)} 2\n")
    assert cli._given_up(v, fd)
    (d / "script.json").write_text('{"beats": [{"text": "fixed"}]}')
    assert not cli._given_up(v, fd)
    (fd / "v").write_text("")  # an old empty marker counts as no failure
    assert not cli._given_up(v, fd)


def test_a_new_scripts_first_beat_is_short_enough_for_the_hook_gate():
    from types import SimpleNamespace
    from channelkit import policy
    import json, tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    beats = [{"text": "Your microwave door is full of tiny holes."}] + [{"text": "word " * 10}] * 8
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 1, "loop": True}))
    v = SimpleNamespace(kind="short", created="2026-12-17T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()))
    r = policy.check_script_shape(v)
    assert not r["ok"] and "first beat has 8 words" in r["detail"]
    beats[0] = {"text": "Your microwave door isn't solid."}
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 1, "loop": True}))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]


def test_a_new_script_names_no_term_and_does_not_end_on_a_question(monkeypatch):
    # founder 2026-12-20: average % viewed is the goal; the hardest falls were term lines and question endings
    from types import SimpleNamespace
    from channelkit import policy
    import json, tempfile, pathlib
    monkeypatch.setattr(policy, "HEADLINE_FROM", "2099-01-01")   # this test is about the ending only
    d = pathlib.Path(tempfile.mkdtemp())
    beats = [{"text": "Your microwave door isn't solid."}] + [{"text": "word " * 10}] * 7 + [
        {"text": "It's called a Faraday cage."}, {"text": "Have you ever looked closely?"}]
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 6, "loop": True}))
    v = SimpleNamespace(kind="short", created="2026-12-21T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()))
    r = policy.check_script_shape(v)
    assert "beat 8 names a term" in r["detail"] and "last line asks the viewer a question" in r["detail"]
    beats[-2:] = [{"text": "The holes are smaller than the waves."}, {"text": "So your microwave door"}]
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 6, "loop": True}))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    v.created = "2026-12-20T01:00:00"   # scripts written before the rule are not failed


def test_cover_frame_puts_the_cover_on_frame_0_of_the_tiktok_and_instagram_cuts_only(tmp_path):
    import shutil
    import subprocess
    import pytest
    from types import SimpleNamespace
    from PIL import Image
    from channelkit import cover
    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg")
    render = tmp_path / "render"
    render.mkdir()
    for name in ("short-youtube", "short-tiktok", "short-instagram"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=108x192:r=30:d=1",
                        "-pix_fmt", "yuv420p", str(render / f"{name}.mp4")], check=True)
    png = tmp_path / "cover.png"
    Image.new("RGB", (1080, 1920), (255, 255, 255)).save(png)
    v = SimpleNamespace(dir=tmp_path)
    assert [f.name for f in cover.social_cuts(v)] == ["short-instagram.mp4", "short-tiktok.mp4"]

    def mean(video, t):
        out = tmp_path / "f.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(out)],
                       check=True)
        return sum(Image.open(out).convert("L").getdata()) / (108 * 192)

    for f in cover.social_cuts(v):
        cover.cover_frame(f, png)
        assert mean(f, 0) > 200 and mean(f, 0.5) < 30      # the cover on frame 0, the film after it
    assert mean(render / "short-youtube.mp4", 0) < 30          # YouTube keeps its own thumbnail


def test_scripts_from_18_december_need_a_headline_and_a_person(monkeypatch):
    from channelkit import policy as _p
    monkeypatch.setattr(_p, "gate_problems", lambda script: [])   # tested on its own below
    from types import SimpleNamespace
    from channelkit import policy
    import json, tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    beats = [{"text": "Your microwave door isn't solid."}] + [{"text": "word " * 10}] * 8
    body = {"beats": beats, "answer_beat": 5, "loop": True}
    (d / "script.json").write_text(json.dumps(body))
    v = SimpleNamespace(kind="short", created="2026-12-18T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()))
    r = policy.check_script_shape(v)
    assert not r["ok"] and "no headline" in r["detail"] and "no `person`" in r["detail"]
    body.update(headline="HE HICCUPPED FOR 68 YEARS", person="you")
    (d / "script.json").write_text(json.dumps(body))
    r = policy.check_script_shape(v)
    assert "exactly one *key* word" in r["detail"] and "no `person`" in r["detail"]
    body.update(headline="HE HICCUPPED FOR *68 YEARS*", person="Charles Osborne, who hiccupped for 68 years")
    beats[3] = {"text": "word " * 10, "headline": "A whole long sentence of a headline here"}
    (d / "script.json").write_text(json.dumps(body))
    r = policy.check_script_shape(v)
    assert not r["ok"] and r["detail"].startswith("beat 3 headline has 8 words")
    beats[3] = {"text": "word " * 10, "headline": "SOMEONE *ANSWERED*"}
    (d / "script.json").write_text(json.dumps(body))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    v.created = "2026-12-17T09:00:00"   # scripts already in the queue (the asparagus film) keep the old rules
    body.pop("headline"); body.pop("person"); beats[3] = {"text": "word " * 10}; body["answer_beat"] = 1
    (d / "script.json").write_text(json.dumps(body))
    assert policy.check_script_shape(v)["ok"]


def test_scripts_from_18_december_open_with_you_and_not_the_title(tmp_path, monkeypatch):
    from channelkit import policy as _p
    monkeypatch.setattr(_p, "gate_problems", lambda script: [])   # tested on its own below
    from types import SimpleNamespace
    from channelkit import policy
    import json
    (tmp_path / "video.json").write_text(json.dumps({"title": "Why Your Ears Pop on a Plane"}))
    body = {"beats": [{"text": "Planes make your ears pop."}] + [{"text": "word " * 10}] * 8, "answer_beat": 5,
            "loop": True, "headline": "WHY EARS *POP*", "person": "a pilot on descent"}
    (tmp_path / "script.json").write_text(json.dumps(body))
    v = SimpleNamespace(kind="short", created="2026-12-18T09:00:00", dir=tmp_path,
                        read=lambda n, default=None: json.loads((tmp_path / n).read_text()))
    r = policy.check_script_shape(v)
    assert not r["ok"] and '"you" opener' in r["detail"] and "restates the title" in r["detail"]
    body["beats"][0] = {"text": "Your ears pop on planes."}
    (tmp_path / "script.json").write_text(json.dumps(body))
    r = policy.check_script_shape(v)
    assert "restates the title" in r["detail"] and '"you" opener' not in r["detail"]
    body["beats"][0] = {"text": "When you land, nothing bursts."}
    (tmp_path / "script.json").write_text(json.dumps(body))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    assert policy.opener_problems("Your hiccups can last 68 years.", "Why Hiccups Last for Years") == []


def test_the_stock_before_you_stop_line_fails_script_shape_and_scores_nothing():
    from types import SimpleNamespace
    import json, pathlib, sys, tempfile
    from channelkit import policy
    d = pathlib.Path(tempfile.mkdtemp())
    beats = [{"text": "Your knuckles never hold bone."}, {"text": "Before you crack again, stop. Why?"}] + [{"text": "word " * 10}] * 8
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 2, "loop": True}))
    v = SimpleNamespace(kind="short", created="2026-12-17T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()) if (d / n).exists() else default)
    r = policy.check_script_shape(v)
    assert not r["ok"] and "beat 1 uses the stock" in r["detail"]
    beats[1] = {"text": "So what is actually popping?"}
    (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 2, "loop": True}))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "yt-script"))
    import hookscore
    plain = "Your empty stomach growls about every 2 hours."
    assert hookscore.score(plain + " Before you blame lunch, stop. Why?")[1] == hookscore.score(plain)[1]


def test_a_queued_shorts_first_line_is_a_contradiction_or_a_shock():
    from types import SimpleNamespace
    import json, pathlib, tempfile
    from channelkit import policy
    d = pathlib.Path(tempfile.mkdtemp())
    v = SimpleNamespace(kind="short", created="2026-12-17T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()) if (d / n).exists() else default)
    for first, ok in [("When you chop, onions shoot gas.", False), ("Your tears aren't from the smell.", True),
                      ("You think that's bone? It's gas.", True), ("Your foot never actually falls asleep.", True),
                      ("Your hiccups can last 68 years.", True), ("Your pillow is full of mites.", True),
                      ("Your ears go muffled on planes.", False)]:
        beats = [{"text": first}] + [{"text": "word " * 10}] * 8
        (d / "script.json").write_text(json.dumps({"beats": beats, "answer_beat": 5, "loop": True}))
        r = policy.check_script_shape(v)
        assert ("neither a contradiction nor a shock" not in r["detail"]) == ok, (first, r["detail"])


def test_unpublished_scripts_from_18_december_hold_the_answer_late(monkeypatch):
    from channelkit import policy as _p
    monkeypatch.setattr(_p, "gate_problems", lambda script: [])   # tested on its own below
    # the founder 2026-12-20: the payoff between 50% and 75% of the words; an uploaded Short is not failed
    from types import SimpleNamespace
    from channelkit import policy
    import json, tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    beats = [{"text": "Your microwave door isn't solid."}] + [{"text": "word " * 10}] * 8
    body = {"beats": beats, "answer_beat": 1, "loop": True, "headline": "IT'S *NOT* SOLID",
            "person": "Ana, who stares into her microwave"}
    (d / "script.json").write_text(json.dumps(body))
    v = SimpleNamespace(kind="short", created="2026-12-19T01:00:00", dir=d,
                        read=lambda n, default=None: json.loads((d / n).read_text()))
    assert "the answer starts at 6% of the words" in policy.check_script_shape(v)["detail"]
    body["answer_beat"] = 5
    (d / "script.json").write_text(json.dumps(body))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]
    body["answer_beat"] = 1
    (d / "script.json").write_text(json.dumps(body))
    (d / "publish.json").write_text(json.dumps({"youtube_id": "abc"}))
    assert policy.check_script_shape(v)["ok"], policy.check_script_shape(v)["detail"]


def _gate_script(**over):
    first = "First frame: a hot street, Jo mid-slurp, hand flying to her forehead"
    beats = [{"text": "When you slurp ice, nothing freezes.", "scene": {"mascot": "none", "shot": first}},
             {"text": "Jo slurps a slush in 5 seconds.", "scene": {"mascot": "none", "shot": "Jo's straw, the level dropping"}}]
    beats += [{"text": "word " * 9, "scene": {"mascot": "none", "shot": "Real anatomy cut-away of the palate"}}] * 7
    beats += [{"text": "It fades in under two minutes.", "scene": {"mascot": "small", "shot": "A timer"}},
              {"text": "It's a trick of the mouth, because", "scene": {"mascot": "big", "shot": "the mascot on a retro TV"}}]
    script = {"beats": beats, "person": "Jo, who gulps a slush (illustrative)"}
    script.update(over)
    return script


def test_the_pre_render_gate_items_a_script_decides_are_checked_before_the_mac():
    # Founder 2026-12-21: the Mac stopped six Shorts twice each on these; the cloud passed them all
    from channelkit import policy
    assert policy.gate_problems(_gate_script()) == []
    s = _gate_script(person="Colin Cherry, the British scientist")
    s["beats"][1] = dict(s["beats"][1], text="In 1953, Colin Cherry played two voices.")
    assert any('"colin") is not named by 3 s' in p for p in policy.gate_problems(s))   # "1953" takes three words
    s = _gate_script()
    s["beats"][0] = dict(s["beats"][0], text="When you slurp a cold slush,")
    s["beats"][1] = dict(s["beats"][1], text="Jo slurps it in 5 seconds.")
    assert any("no twist by 4 s" in p for p in policy.gate_problems(s))
    s = _gate_script()
    s["beats"][1] = dict(s["beats"][1], scene={"mascot": "none", "shot": "Camera dives into her mouth toward the palate"})
    assert any("beat 1 goes inside the body" in p for p in policy.gate_problems(s))
    s = _gate_script()
    s["beats"][-1] = dict(s["beats"][-1], text="Next time it stabs, remember:")
    assert any("tells the viewer to do something" in p for p in policy.gate_problems(s))
    s = _gate_script()
    for i in (1, 3, 4, 5):
        s["beats"][i] = dict(s["beats"][i], scene={"mascot": "small", "shot": "the mascot"})
    probs = policy.gate_problems(s)
    assert any("the mascot is in 6 beats" in p for p in probs) and any("the mascot in beat 1 starts before 6 s" in p for p in probs)
    s = _gate_script()
    s["beats"][-1] = dict(s["beats"][-1], scene={"mascot": "none", "shot": "the street"})
    assert "the mascot is not in the last beat" in policy.gate_problems(s)
    assert policy._person_word("a night-shift nurse who yawns") == "nurse"


def test_cut_and_illustrative_source_entries_need_no_url(tmp_path):
    from types import SimpleNamespace
    import json
    from channelkit import policy
    (tmp_path / "script.json").write_text(json.dumps({"beats": [{"text": "Marco chops 20 onions."}]}))
    src = [{"claim": "cells break", "url": "https://example.org", "checked": True},
           {"claim": "20 onions and 3 PM", "url": None, "checked": True}]
    (tmp_path / "sources.json").write_text(json.dumps(src))
    v = SimpleNamespace(read=lambda n, default=None: json.loads((tmp_path / n).read_text()))
    assert not policy.check_sources(v)["ok"]
    src[1]["kind"] = "illustrative"
    src.append({"claim": "cooked onions stop the gas", "checked": False, "kind": "cut"})
    (tmp_path / "sources.json").write_text(json.dumps(src))
    assert policy.check_sources(v)["ok"]


def test_the_mac_films_a_short_that_opens_differently_from_the_last_one_first(monkeypatch):
    from types import SimpleNamespace
    from channelkit import cli, policy
    assert policy.opener_shape("Your forehead is lying to you.") == "your"
    assert policy.opener_shape("When you slurp ice, nothing freezes.") == "when you"
    monkeypatch.setattr(cli, "_last_opener", lambda: "your")
    mk = lambda t: SimpleNamespace(id="x", read=lambda n, default=None: {"beats": [{"text": t}]})
    assert cli._same_opener_as_last(mk("Your foot never actually falls asleep."))
    assert not cli._same_opener_as_last(mk("You think yawning means boredom?"))
