"""The 3D asset library (renderers/blender/assets.py) without the network: ambientCG maps, CC0 zip packs, licences."""
import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("assets3d", ROOT / "renderers" / "blender" / "assets.py")
assets = importlib.util.module_from_spec(spec); spec.loader.exec_module(assets)


def zbytes(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "CACHE", tmp_path / "3d")
    reg = {"packs": {"quaternius/nature": {"page": "https://quaternius.itch.io/x", "licence": "CC0 1.0", "url": None},
                     "other/by": {"page": "https://example.org/y", "licence": "CC-BY 4.0", "url": None}}}
    (tmp_path / "packs.json").write_text(json.dumps(reg))
    monkeypatch.setattr(assets, "PACKS_FILE", tmp_path / "packs.json")
    return tmp_path / "3d"


def test_ambientcg_maps_land_under_poly_haven_names(cache):
    data = zbytes({"Bricks076_1K-JPG_Color.jpg": b"c", "Bricks076_1K-JPG_NormalGL.jpg": b"n",
                   "Bricks076_1K-JPG_NormalDX.jpg": b"dx", "Bricks076_1K-JPG_Roughness.jpg": b"r",
                   "Bricks076_1K-JPG_Displacement.jpg": b"d"})
    out = {k: cache / "tex" / f"Bricks076_{k}.jpg" for k in ("diff", "nor", "rough")}
    assets._ambient_extract("Bricks076", data, out)
    assert [out[k].read_bytes() for k in ("diff", "nor", "rough")] == [b"c", b"n", b"r"]


def test_ambientcg_zip_without_a_map_fails(cache):
    out = {k: cache / "tex" / f"X_{k}.jpg" for k in ("diff", "nor", "rough")}
    with pytest.raises(RuntimeError, match="rough"):
        assets._ambient_extract("X", zbytes({"X_1K-JPG_Color.jpg": b"c", "X_1K-JPG_NormalGL.jpg": b"n"}), out)


def test_add_pack_keeps_gltf_models_and_textures_flat(cache):
    data = zbytes({"Pack/FBX/Tree_1.fbx": b"f", "Pack/OBJ/Tree_1.obj": b"o", "Pack/glTF/Tree_1.gltf": b"{}",
                   "Pack/glTF/Tree_1.bin": b"b", "Pack/glTF/Leaves.png": b"p", "__MACOSX/._Tree_1.gltf": b"x",
                   "Pack/License.txt": b"CC0"})
    dest = assets.add_pack("quaternius/nature", data)
    assert sorted(p.name for p in dest.iterdir()) == [".done", "Leaves.png", "Tree_1.bin", "Tree_1.gltf"]
    assert assets.library()["packs/quaternius/nature"] == ["Tree_1"]


def test_packs_must_be_registered_and_cc0(cache):
    data = zbytes({"a.glb": b"g"})
    with pytest.raises(RuntimeError, match="not in packs.json"):
        assets.add_pack("nobody/pack", data)
    with pytest.raises(RuntimeError, match="not CC0"):
        assets.add_pack("other/by", data)


def test_pack_without_url_says_how_to_add_it(cache):
    with pytest.raises(RuntimeError, match="add-pack quaternius/nature"):
        assets.pack("quaternius/nature")


def test_zip_without_gltf_is_refused(cache):
    with pytest.raises(RuntimeError, match="no .glb or .gltf"):
        assets.add_pack("quaternius/nature", zbytes({"Tree.fbx": b"f"}))


def test_registry_is_all_cc0():
    reg = json.loads((ROOT / "renderers" / "blender" / "packs.json").read_text())["packs"]
    assert reg and all(m["licence"] == "CC0 1.0" and m["page"].startswith("https://") for m in reg.values())
