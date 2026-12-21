import pytest

from channelkit import guide, installer, modes


def test_every_choice_in_the_data_file_is_real():
    d = guide.load()
    for p in d["presenters"].values():
        assert p["mascot"] in installer.MASCOTS and all(m in modes.MODES for m in p["modes"])
    assert set(d["looks"]) <= set(modes.MODES)
    assert "ai_avatar" not in d["presenters"]   # the owner excluded realistic AI avatars
    assert len(d["voices"]["free"]) == 8 and d["voices"]["default"] in d["voices"]["free"]
    for k, v in d["voices"]["free"].items():
        assert "non-commercial" not in v["licence"].lower() and "NC" not in v["licence"], k
    assert d["recommend"][-1].get("when") is None and d["sources"]


def test_sample_and_model_urls():
    assert guide.voice_path("en_GB-northern_english_male-medium") == "en/en_GB/northern_english_male/medium"
    assert guide.sample_url("en_US-joe-medium").endswith("en/en_US/joe/medium/samples/speaker_0.mp3")
    assert guide.model_url("en_US-joe-medium").endswith("en/en_US/joe/medium/en_US-joe-medium.onnx")


@pytest.mark.parametrize("answers, want", [
    ({}, dict(presenter="faceless", look="motion2d", film="github", script="explainer", voice="en_GB-cori-high")),
    ({"why": "sell", "on_camera": "yes", "time": "little"}, dict(presenter="own_face", look="footage_edit", voice="record")),
    ({"why": "teach", "on_camera": "hands", "time": "some"}, dict(presenter="hands_screen", script="tutorial")),
    ({"why": "audience", "money": "low"}, dict(look="film3d", film="gpu", gpu_cap=30)),
    ({"why": "personal", "on_camera": "voice"}, dict(voice="clone")),
    ({"why": "teach"}, dict(look="motion2d", script="tutorial")),
])
def test_recommend(answers, want):
    rec = guide.recommend(answers)
    assert {k: rec[k] for k in want} == want
    assert rec["why"] and all(rec["labels"].values())


def test_recommendation_always_installs():
    for why in ("audience", "sell", "teach", "personal", "fun"):
        for cam in ("no", "voice", "hands", "yes"):
            for money in ("zero", "low"):
                rec = guide.recommend({"why": why, "on_camera": cam, "money": money, "time": "some"})
                flags = guide.init_flags(rec)
                a = installer.derive(dict(zip([f[2:].replace("-", "_") for f in flags[::2]], flags[1::2]),
                                          slug="x-brand", platforms=["youtube"], shorts="founder_approval",
                                          accent="#000000", bg="#ffffff", credits_cap=0, mascot=""))
                assert installer.problems(a) == [], (why, cam, money, rec)


def test_unknown_answer_is_refused():
    with pytest.raises(ValueError, match="on_camera"):
        guide.recommend({"on_camera": "maybe"})


def test_cli(capsys):
    assert guide.main(["recommend", "--why", "teach"]) == 0
    assert "init flags: --presenter faceless" in capsys.readouterr().out
    assert guide.main(["voices"]) == 0 and "speaker_0.mp3" in capsys.readouterr().out
    assert guide.main(["get-voice", "nope"]) == 1
