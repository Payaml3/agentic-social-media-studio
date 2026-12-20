import shutil

import pytest

from channelkit import cli, config, installer, modes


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
    assert cfg["publishing"]["platforms"] == ["youtube", "tiktok"] and cfg["publishing"]["shorts"] == "founder_approval"
    assert cfg["style"]["palette"]["accent"] == "#00AAFF" and cfg["style"]["palette"]["bg"] == "#001122"
    assert cfg["budget"]["higgsfield"]["monthly_credits_cap"] == 0 and cfg["budget"]["higgsfield"]["per_short_max"] == 0
    assert modes.current(cfg) == "motion2d" and modes.check("deep-sea-daily", cfg) == []
    assert d.name == "deep-sea-daily" and (repo / "MAC").read_text() == "my-brand\n"


def test_bad_answers_create_nothing(repo):
    a = installer.ask(dict(ANSWERS, mode="ar", mascot="none", platforms="youtube,myspace", accent="blue"), yes=True)
    with pytest.raises(ValueError) as e:
        installer.install(a)
    assert "pick mascot 2d" in str(e.value) and "platforms" in str(e.value) and "accent" in str(e.value)
    assert not (repo / "deep-sea-daily").exists()


def test_own_repo_never_takes_the_mac_from_a_brand_still_here(repo):
    shutil.copytree(repo / "_template", repo / "my-brand")
    a = installer.ask(dict(ANSWERS), yes=True)
    with pytest.raises(ValueError, match="delete the other brand folders"):
        installer.install(a, own_repo=True)
    assert (repo / "MAC").read_text() == "my-brand\n"
    shutil.rmtree(repo / "my-brand")
    installer.install(a, own_repo=True)
    assert (repo / "MAC").read_text() == "" and (repo / "DEFAULT").read_text().strip() == "deep-sea-daily"


def test_the_mac_is_never_offered_to_a_new_brand(repo):
    a = installer.ask(dict(ANSWERS, mode="film3d"), yes=True)
    installer.install(a)
    assert "mac" not in modes.machines("deep-sea-daily", "film3d")
    assert any("never the Mac" in w for w in installer.warnings(a))


def test_cli_init(repo, capsys):
    args = ["init", "--yes"] + [x for k, v in ANSWERS.items() for x in (f"--{k.replace('_', '-')}", v)]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "Created" in out and "renders on ubuntu, local" in out and "roles --live" in out
