"""tools/engine.py: upgrades replace only the engine, never a brand's files; imports leave the brand behind."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine  # noqa: E402

MANIFEST = {
    "upstream": "example/engine",
    "engine": ["channelkit/", "tools/engine.py", ".github/workflows/publish.yml", "engine.json"],
    "protected": ["brands/DEFAULT", "founder/", "videos/", "data/", "README.md"],
    "import": {"own": ["engine.json", "tools/engine.py"], "exclude": ["channelkit/secret_plan.md"],
               "replace": [["Acme TV", "My Brand"], ["acme-tv", "my-brand"]], "forbid": ["(?i)acme"]},
}


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def _engine(root: Path, files: dict[str, str], manifest: dict | None = None) -> Path:
    _write(root, {"engine.json": json.dumps(manifest or MANIFEST), **files})
    return root


def test_upgrade_replaces_the_engine_and_leaves_the_brand_alone(tmp_path):
    up = _engine(tmp_path / "up", {"channelkit/a.py": "new a", "channelkit/b.py": "new b", "tools/engine.py": "x",
                                   ".github/workflows/publish.yml": "new wf"})
    brand = _engine(tmp_path / "brand", {"channelkit/a.py": "old a", "channelkit/gone.py": "old",
                                         "brands/my-brand/config.yaml": "mine", "founder/status.md": "mine",
                                         "videos/my-brand/v1/video.json": "{}", "README.md": "my readme",
                                         ".github/workflows/publish.yml": "old wf"})
    r = engine.upgrade(brand, None, "main", up, dry_run=False, skip_workflows=False)
    assert r["added"] == ["channelkit/b.py", "tools/engine.py"]
    assert set(r["changed"]) == {"channelkit/a.py", ".github/workflows/publish.yml"}
    assert r["removed"] == ["channelkit/gone.py"]
    assert (brand / "channelkit/a.py").read_text() == "new a" and not (brand / "channelkit/gone.py").exists()
    for f, text in {"brands/my-brand/config.yaml": "mine", "founder/status.md": "mine", "README.md": "my readme"}.items():
        assert (brand / f).read_text() == text
    assert json.loads((brand / ".engine-version").read_text())["commit"] == "local"


def test_dry_run_writes_nothing_and_skip_workflows_keeps_them(tmp_path):
    up = _engine(tmp_path / "up", {"channelkit/a.py": "new", ".github/workflows/publish.yml": "new wf"})
    brand = _engine(tmp_path / "brand", {"channelkit/a.py": "old", ".github/workflows/publish.yml": "old wf"})
    r = engine.upgrade(brand, None, "main", up, dry_run=True, skip_workflows=True)
    assert r["changed"] == ["channelkit/a.py"]
    assert (brand / "channelkit/a.py").read_text() == "old" and not (brand / ".engine-version").exists()


@pytest.mark.parametrize("entry", ["founder/", "brands/my-brand/", "videos/x/", "../outside", "README.md"])
def test_an_upstream_manifest_that_reaches_into_brand_files_is_refused(tmp_path, entry):
    bad = {**MANIFEST, "engine": MANIFEST["engine"] + [entry]}
    up = _engine(tmp_path / "up", {"channelkit/a.py": "x"}, bad)
    brand = _engine(tmp_path / "brand", {})
    with pytest.raises(SystemExit):
        engine.upgrade(brand, None, "main", up, dry_run=True, skip_workflows=False)


def test_import_rewrites_the_brand_away_and_keeps_engine_owned_files(tmp_path):
    eng = _engine(tmp_path / "eng", {"tools/engine.py": "engine's own", "channelkit/old.py": "removed upstream"})
    src = tmp_path / "acme"
    _write(src, {"channelkit/a.py": 'NAME = "Acme TV"  # brands/acme-tv/', "channelkit/secret_plan.md": "Acme only",
                 "tools/engine.py": "the brand's copy", "brands/acme-tv/config.yaml": "name: Acme TV",
                 "channelkit/logo.bin": "\x00binary"})
    r = engine.import_from(src, eng, dry_run=False)
    assert (eng / "channelkit/a.py").read_text() == 'NAME = "My Brand"  # brands/my-brand/'
    assert (eng / "tools/engine.py").read_text() == "engine's own"
    assert not (eng / "channelkit/secret_plan.md").exists() and not (eng / "brands").exists()
    assert r["removed"] == ["channelkit/old.py"]
    assert engine.check(eng) == []
    assert engine.import_from(src, eng, dry_run=False) == {"added": [], "changed": [], "removed": []}


def test_check_finds_what_the_rules_missed(tmp_path):
    eng = _engine(tmp_path / "eng", {"docs/x.md": "made for ACME by hand"})
    assert engine.check(eng) == ["docs/x.md:1: made for ACME by hand"]


def test_this_repo_is_clean_and_its_manifest_is_safe():
    m = engine.load_manifest(engine.ROOT)
    assert engine.check_safe(m) == []
    assert engine.check(engine.ROOT) == []
