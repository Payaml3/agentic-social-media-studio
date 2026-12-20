"""Fetch the CC0 assets a kit needs into data/cache/3d (gitignored), and record each one's licence and source in
data/cache/3d/LICENSES.json. Plain Python, no bpy needed. Sources (all CC0 1.0, free for commercial use, no credit):
Poly Haven (models, textures, skies), Kenney (prop kits), ambientCG (textures) and the zip packs in packs.json
(Quaternius, KayKit and any other CC0 pack). See docs/3d-libraries.md.

    python renderers/blender/assets.py street desk          # fetch what these kits list in ASSETS
    python renderers/blender/assets.py add-pack quaternius/ultimate-nature ~/Downloads/pack.zip   # import a zip
    python renderers/blender/assets.py list                 # what the local library holds
    python renderers/blender/assets.py search chair [textures|hdris]   # find Poly Haven ids by word
"""
import ast
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache" / "3d"
API = "https://api.polyhaven.com"
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor()); _op.addheaders = [("User-Agent", "Mozilla/5.0 (odd-signal-renderer/1.0)")]


def _get(url):
    with _op.open(url, timeout=60) as r:
        return json.load(r)


def _dl(url, path: Path):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with _op.open(url, timeout=300) as r:
        path.write_bytes(r.read())


KENNEY = "https://kenney.nl"


def kenney_kit(pack: str) -> Path:
    """Download a Kenney CC0 pack once and keep its 'Models/GLB format' folder (models plus Textures/)."""
    import io
    import re
    import zipfile
    dest = CACHE / "kenney" / pack
    if (dest / ".done").exists():
        return dest
    with _op.open(f"{KENNEY}/assets/{pack}", timeout=60) as r:
        page = r.read().decode("utf-8", "replace")
    m = re.search(r"data-download-id=['\"]([^'\"]+)", page)
    if not m:
        raise RuntimeError(f"kenney: no download id on {pack}")
    req = urllib.request.Request(f"{KENNEY}/download-link/{m.group(1)}", headers={"Referer": f"{KENNEY}/assets/{pack}"})
    with _op.open(req, timeout=60) as r:  # needs the page's session cookie
        url = json.load(r)["url"]
    with _op.open(url, timeout=300) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    for n in z.namelist():
        if "Models/GLB format/" in n and not n.endswith("/"):
            out = dest / n.split("Models/GLB format/", 1)[1]
            out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(z.read(n))
    (dest / ".done").write_text(url.split("?")[0])
    return dest


AMBIENTCG = "https://ambientcg.com"
# ambientCG map suffix -> the names lib.pbr() reads (same as Poly Haven's: diff, nor, rough)
AMBIENT_MAPS = {"Color": "diff", "NormalGL": "nor", "Roughness": "rough"}


def ambientcg(asset: str, res: str = "1K") -> list[Path]:
    """Download one ambientCG CC0 material (ids: ambientcg.com, e.g. Bricks105) as <res>-JPG and keep its colour, OpenGL normal and roughness maps as
    tex/<asset>_diff.jpg, _nor.jpg and _rough.jpg, so lib.pbr(name, asset) works as for Poly Haven textures."""
    out = {kind: CACHE / "tex" / f"{asset}_{kind}.jpg" for kind in AMBIENT_MAPS.values()}
    if all(p.exists() for p in out.values()):
        return list(out.values())
    with _op.open(f"{AMBIENTCG}/get?file={asset}_{res}-JPG.zip", timeout=300) as r:
        data = r.read()
    return _ambient_extract(asset, data, out)


def _ambient_extract(asset: str, data: bytes, out: dict) -> list[Path]:
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        stem = Path(n).stem  # e.g. Bricks076_1K-JPG_NormalGL or older Bricks076_1K_NormalGL
        for suffix, kind in AMBIENT_MAPS.items():
            if stem.endswith("_" + suffix) and n.lower().endswith(".jpg"):
                out[kind].parent.mkdir(parents=True, exist_ok=True); out[kind].write_bytes(z.read(n))
    missing = [k for k, p in out.items() if not p.exists()]
    if missing:
        raise RuntimeError(f"ambientcg: {asset} zip has no {', '.join(missing)} map")
    return list(out.values())


PACKS_FILE = Path(__file__).parent / "packs.json"
MODEL_EXT = (".glb", ".gltf")
KEEP_EXT = MODEL_EXT + (".bin", ".png", ".jpg", ".jpeg")


def packs() -> dict:
    """The zip-pack registry: '<source>/<pack>' -> page, licence and an optional direct zip url."""
    return json.loads(PACKS_FILE.read_text())["packs"]


def _pack_meta(key: str) -> dict:
    reg = packs()
    if key not in reg:
        raise RuntimeError(f"pack {key} is not in packs.json: add it with its page and licence first")
    meta = reg[key]
    if meta.get("licence") != "CC0 1.0":
        raise RuntimeError(f"pack {key} is {meta.get('licence')!r}, not CC0 1.0: only CC0 packs are used")
    return meta


def add_pack(key: str, data: bytes) -> Path:
    """Unpack a CC0 zip pack into packs/<source>/<pack>/, keeping only glTF/GLB models and their textures, flattened
    by file name so lib.pack_model(key, name) finds <name>.glb or <name>.gltf. Older packs without glTF need converting."""
    import io
    import zipfile
    _pack_meta(key)
    dest = CACHE / "packs" / key
    z = zipfile.ZipFile(io.BytesIO(data))
    names = [n for n in z.namelist() if not n.endswith("/") and n.lower().endswith(KEEP_EXT) and "__MACOSX" not in n]
    models = [n for n in names if n.lower().endswith(MODEL_EXT)]
    if not models:
        raise RuntimeError(f"pack {key}: the zip has no .glb or .gltf models")
    # Prefer a glTF folder when the pack ships several formats with the same textures
    for n in names:
        out = dest / Path(n).name
        if out.exists() and "gltf" not in n.lower():
            continue
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(z.read(n))
    (dest / ".done").write_text(str(len(models)))
    return dest


def pack(key: str) -> Path:
    """Make sure a registered pack is in the local library: already there, or downloaded from its url."""
    meta = _pack_meta(key)
    dest = CACHE / "packs" / key
    if (dest / ".done").exists():
        return dest
    if not meta.get("url"):
        raise RuntimeError(f"pack {key} has no direct url: download it from {meta['page']} and run\n"
                           f"  python renderers/blender/assets.py add-pack {key} <zip>")
    with _op.open(meta["url"], timeout=600) as r:
        return add_pack(key, r.read())


def library() -> dict:
    """What the local library holds, by source: model names per pack, texture sets, skies."""
    out = {"models": sorted(p.name for p in (CACHE / "models").glob("*") if p.is_dir()),
           "textures": sorted({p.stem.rsplit("_", 1)[0] for p in (CACHE / "tex").glob("*_diff.jpg")}),
           "hdri": sorted(p.stem for p in (CACHE / "hdri").glob("*.hdr"))}
    for kind in ("kenney", "packs"):
        root = CACHE / kind
        for d in sorted(p for p in root.rglob(".done")):
            out[f"{kind}/{d.parent.relative_to(root).as_posix()}"] = sorted(
                f.stem for f in d.parent.rglob("*") if f.suffix.lower() in MODEL_EXT)
    return out


def search(word: str, kind: str = "models") -> list[str]:
    """Poly Haven asset ids (models, textures or hdris) whose name, tags or categories mention a word."""
    w = word.lower()
    found = _get(f"{API}/assets?t={kind}")
    return sorted(a for a, m in found.items()
                  if w in a.lower() or w in m.get("name", "").lower()
                  or any(w in t.lower() for t in m.get("tags", []) + m.get("categories", [])))


def kit_assets(kit: str) -> dict:
    """Read ASSETS from kits/<kit>.py without importing bpy."""
    tree = ast.parse((Path(__file__).parent / "kits" / f"{kit}.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "ASSETS":
            return ast.literal_eval(node.value)
    return {}


def fetch(kit: str) -> list[str]:
    need = kit_assets(kit); got = []
    for m in need.get("models", []):
        f = _get(f"{API}/files/{m}")["gltf"]["1k"]["gltf"]
        _dl(f["url"], CACHE / "models" / m / f"{m}.gltf")
        for rel, inc in f.get("include", {}).items():
            _dl(inc["url"], CACHE / "models" / m / rel)
        got.append(m)
    for t in need.get("textures", []):
        f = _get(f"{API}/files/{t}")
        for key, kind in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
            _dl(f[key]["1k"]["jpg"]["url"], CACHE / "tex" / f"{t}_{kind}.jpg")
        got.append(t)
    for h in need.get("hdri", []):
        _dl(_get(f"{API}/files/{h}")["hdri"]["1k"]["hdr"]["url"], CACHE / "hdri" / f"{h}.hdr")
        got.append(h)
    kenney_packs = list(need.get("kenney", {}))
    for k in kenney_packs:
        kenney_kit(k)
    ambient = list(need.get("ambientcg", []))
    for a in ambient:
        ambientcg(a)
    zips = list(need.get("packs", {}))
    for key in zips:
        dest = pack(key)
        for name in need["packs"][key]:
            if not any((dest / f"{name}{ext}").exists() for ext in MODEL_EXT):
                raise RuntimeError(f"pack {key} has no model {name}: see `assets.py list`")
    lic_path = CACHE / "LICENSES.json"
    lic = json.loads(lic_path.read_text()) if lic_path.exists() else {}
    for a in got:
        lic[a] = {"source": f"https://polyhaven.com/a/{a}", "licence": "CC0 1.0"}
    for k in kenney_packs:
        lic["kenney/" + k] = {"source": f"{KENNEY}/assets/{k}", "licence": "CC0 1.0"}
        got.append(k)
    for a in ambient:
        lic["ambientcg/" + a] = {"source": f"{AMBIENTCG}/view?id={a}", "licence": "CC0 1.0"}
        got.append(a)
    for key in zips:
        lic["packs/" + key] = {"source": packs()[key]["page"], "licence": "CC0 1.0"}
        got.append(key)
    lic_path.parent.mkdir(parents=True, exist_ok=True)
    lic_path.write_text(json.dumps(lic, indent=1, sort_keys=True))
    return got


def main(argv: list[str]) -> None:
    if argv[:1] == ["add-pack"] and len(argv) == 3:
        dest = add_pack(argv[1], Path(argv[2]).expanduser().read_bytes())
        print(argv[1], "->", dest)
    elif argv[:1] == ["search"] and len(argv) in (2, 3):
        print("\n".join(search(argv[1], *argv[2:])))
    elif argv[:1] == ["list"]:
        for k, v in library().items():
            print(f"{k} ({len(v)}): {', '.join(v)}")
    else:
        for k in argv or ["street", "desk"]:
            print(k, len(fetch(k)), "assets")


if __name__ == "__main__":
    main(sys.argv[1:])
