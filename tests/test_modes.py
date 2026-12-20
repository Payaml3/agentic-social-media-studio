import pytest

from channelkit import modes


def test_mode_falls_back_to_legacy_format_then_cards():
    assert modes.current({"style": {"format": "ar"}}) == "ar"
    assert modes.current({}) == "cards"
    assert modes.current({"production": {"mode": "film3d"}, "style": {"format": "ar"}}) == "film3d"
    with pytest.raises(ValueError):
        modes.current({"production": {"mode": "hologram"}})


def test_mac_is_my_brand_only():
    assert "mac" in modes.machines("my-brand", "film3d")
    assert "mac" not in modes.machines("deep-sea-daily", "film3d")
    cfg = {"production": {"mode": "film3d", "render": {"machine": "mac"}}}
    assert any("brands/MAC" in p for p in modes.check("deep-sea-daily", cfg))
    assert modes.check("my-brand", cfg) == []


def test_planned_modes_are_refused(monkeypatch):
    monkeypatch.setitem(modes.MODES, "hologram", {"ready": False, "needs": [], "machines": ["local"], "what": ""})
    assert "not built yet" in modes.check("x", {"production": {"mode": "hologram"}})[0]


def test_my_brand_resolves_to_its_current_format():
    from channelkit import config
    assert modes.current(config.load_brand("my-brand")) == "ar"
    assert modes.check("my-brand", config.load_brand("my-brand")) == []
