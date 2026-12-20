"""Every test runs against the example brand in tests/fixtures, never the repo's own brand, videos or data.

A brand repo's own config (its slots, caps and roles) must not change what the engine's tests expect, and a test
must never write into the real videos/ or data/. Each test gets a fresh copy of the fixtures in its tmp folder;
a test that patches config itself still wins, because its monkeypatch runs after this fixture.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from channelkit import config

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def example_brand(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("engine-fixtures")
    shutil.copytree(FIXTURES, root, dirs_exist_ok=True)
    monkeypatch.delenv("BRAND", raising=False)
    monkeypatch.setattr(config, "_selected", None, raising=False)
    monkeypatch.setattr(config, "BRANDS", root / "brands")
    monkeypatch.setattr(config, "videos_dir", lambda: root / "videos" / config.brand())

    def data_dir() -> Path:
        d = root / "data" / config.brand()
        d.mkdir(parents=True, exist_ok=True)
        return d

    monkeypatch.setattr(config, "data_dir", data_dir)
    yield root
