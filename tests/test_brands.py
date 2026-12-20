import json

import pytest

from channelkit import brands, budget, config, dashboard


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    yield


def test_new_brand_from_template(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BRANDS", tmp_path / "brands")
    import shutil
    shutil.copytree(config.ROOT / "brands" / "_template", tmp_path / "brands" / "_template")
    d = brands.new_brand("deep-sea-daily", "Deep Sea Daily", owner="Sam", niche="ocean science")
    cfg = config.load_brand("deep-sea-daily")
    assert cfg["channel"]["name"] == "Deep Sea Daily" and cfg["channel"]["owner"] == "Sam"
    for f in ("roles.json", "config.yaml", "brand.md", "voice.md"):
        assert not any(k in (d / f).read_text() for k in ("{slug}", "{name}", "{owner}")), f
    assert config.brands() == ["deep-sea-daily"]
    with pytest.raises(FileExistsError):
        brands.new_brand("deep-sea-daily", "Again")


def test_engine_has_no_brand_names():
    for p in (config.ROOT / "channelkit").glob("*.py"):
        text = p.read_text()
        assert "My Brand" not in text, p


def test_budget_caps_refuse_overspend():
    ok, _ = budget.allow(35, "v1", "long", "video_clip")
    assert ok
    budget.record(35, "v1", "video_clip")
    ok, why = budget.allow(35, "v1", "long", "video_clip")
    assert not ok and "clip" in why
    ok, why = budget.allow(10_000)
    assert not ok and "monthly" in why


def test_role_commands_cover_every_role():
    cmds = brands.role_commands("my-brand")
    assert len(cmds) == 11 and all(c[2] == "propose" for c in cmds)
    assert "qa-policy" in [c[3] for c in cmds]


def test_dashboard_builds(tmp_path):
    out = dashboard.build(tmp_path / "dash")
    page = out.read_text()
    assert "/*DATA*/null" not in page and "My Brand" in page
