import re
import shutil

import pytest
import yaml

from channelkit import cli, config, installer, modes, shape


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BRANDS", tmp_path / "brands")
    shutil.copytree(config.ROOT / "brands" / "_template", tmp_path / "brands" / "_template")
    (tmp_path / "brands" / "MAC").write_text("my-brand\n")
    return tmp_path / "brands"


ANSWERS = dict(slug="deep-sea-daily", name="Deep Sea Daily", owner="Sam", niche="ocean science", audience="18-30",
               mode="motion2d", style="flat chalkboard", platforms="youtube,tiktok", accent="#00AAFF", bg="#001122")


def test_init_writes_every_answer_into_the_config(repo):
    a = installer.ask(dict(ANSWERS), yes=True)
    d = installer.install(a)
    cfg = config.load_brand("deep-sea-daily")
    p = cfg["production"]
    assert (p["mode"], p["mascot"], p["style"], p["tts_provider"]) == ("motion2d", "none", "flat chalkboard", "piper")
    assert p["tts_voice_id"] == "voices/en_GB-cori-high.onnx" and p["presenter"] == "faceless"
    assert "render3d" not in p
    assert cfg["publishing"]["platforms"] == ["youtube", "tiktok"] and cfg["publishing"]["shorts"] == "founder_approval"
    assert cfg["style"]["palette"]["accent"] == "#00AAFF" and cfg["style"]["palette"]["bg"] == "#001122"
    assert cfg["budget"]["higgsfield"]["monthly_credits_cap"] == 0 and cfg["budget"]["higgsfield"]["per_short_max"] == 0
    assert cfg["script_rules"] == {"enabled": True} and shape.rules(cfg) == shape.DEFAULTS
    assert modes.current(cfg) == "motion2d" and modes.check("deep-sea-daily", cfg) == []
    assert d.name == "deep-sea-daily" and (repo / "MAC").read_text() == "my-brand\n"


def test_bad_answers_create_nothing(repo):
    a = installer.ask(dict(ANSWERS, mode="ar", mascot="none", presenter="cartoon_2d", platforms="youtube,myspace",
                           accent="blue", voice="en_GB-alan-medium"), yes=True)
    with pytest.raises(ValueError) as e:
        installer.install(a)
    for bit in ("pick mascot 2d", "platforms", "accent", "voice must be a free voice"):
        assert bit in str(e.value)
    assert not (repo / "deep-sea-daily").exists()


def test_presenter_picks_the_look_and_mascot(repo):
    a = installer.ask(dict(ANSWERS, mode=None, presenter="own_face", voice="record", script="free"), yes=True)
    assert (a["mode"], a["mascot"], a["film"]) == ("footage_edit", "none", "github")
    installer.install(a)
    cfg = config.load_brand("deep-sea-daily")
    assert cfg["production"]["tts_provider"] == "record" and cfg["script_rules"] == {"enabled": False}
    with pytest.raises(ValueError, match="goes with footage_edit"):
        installer.install(installer.ask(dict(ANSWERS, slug="other-one", presenter="own_face", mode="film3d"), yes=True))


def test_script_preset_is_written_and_read(repo):
    installer.install(installer.ask(dict(ANSWERS, script="tutorial"), yes=True))
    cfg = config.load_brand("deep-sea-daily")
    r = shape.rules(cfg)
    assert r["loop"] is False and r["words"] == [80, 160] and r["answer_by_words"] == 25 and r["headline"] is True


def test_own_repo_never_takes_the_mac_from_a_brand_still_here(repo):
    shutil.copytree(repo / "_template", repo / "my-brand")
    a = installer.ask(dict(ANSWERS), yes=True)
    with pytest.raises(ValueError, match="delete the other brand folders"):
        installer.install(a, own_repo=True)
    assert (repo / "MAC").read_text() == "my-brand\n"
    shutil.rmtree(repo / "my-brand")
    installer.install(a, own_repo=True)
    assert (repo / "MAC").read_text() == "" and (repo / "DEFAULT").read_text().strip() == "deep-sea-daily"


def test_3d_on_your_own_mac(repo):
    (repo / "MAC").write_text("")
    a = installer.ask(dict(ANSWERS, mode="film3d", film="mac"), yes=True)
    with pytest.raises(ValueError, match="--own-repo"):
        installer.install(a)
    installer.install(a, own_repo=True)
    assert (repo / "MAC").read_text().strip() == "deep-sea-daily"
    assert "mac" in modes.machines("deep-sea-daily", "film3d")
    cfg = config.load_brand("deep-sea-daily")
    assert cfg["production"]["render3d"] == {"backend": "local"} and cfg["production"]["render"] == {"machine": "mac"}
    assert any("FILM_MACHINE" in w for w in installer.warnings(a))


def test_3d_on_a_rented_gpu_with_a_cap(repo):
    a = installer.ask(dict(ANSWERS, mode="film3d", gpu_cap="12"), yes=True)
    assert a["film"] == "gpu"
    installer.install(a)
    p = config.load_brand("deep-sea-daily")["production"]
    assert p["render3d"] == {"backend": "runpod", "runpod": {"monthly_usd_cap": 12}}
    assert "mac" not in modes.machines("deep-sea-daily", "film3d") and (repo / "MAC").read_text() == "my-brand\n"
    assert any("RUNPOD_API_KEY" in w and "12 USD" in w for w in installer.warnings(a))
    with pytest.raises(ValueError, match="need a filming machine"):
        installer.install(installer.ask(dict(ANSWERS, slug="no-machine", mode="film3d", film="github"), yes=True))


def test_template_config_is_valid_yaml_with_script_rules():
    t = (config.ROOT / "brands" / "_template" / "config.yaml").read_text()
    filled = re.sub(r"\{(slug|name|owner|niche|audience|country|due)\}", "x", t)
    assert yaml.safe_load(filled)["script_rules"] == {"enabled": True}
    assert "never render on the Mac" not in t


def test_cli_init(repo, capsys):
    args = ["init", "--yes"] + [x for k, v in ANSWERS.items() for x in (f"--{k.replace('_', '-')}", v)]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "Created" in out and "renders on ubuntu, local" in out and "roles --live" in out
    assert "get-voice en_GB-cori-high" in out
