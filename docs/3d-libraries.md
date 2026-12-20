# Free 3D libraries for the Blender renderer

The rule: a 3D asset goes into a video only if it is **CC0 1.0** (public domain: commercial use, no credit, no
permission). `renderers/blender/assets.py` fetches the assets a kit lists in `ASSETS` into `data/cache/3d`
(gitignored) and records each one in `data/cache/3d/LICENSES.json`. Zip packs must be in
`renderers/blender/packs.json` with `"licence": "CC0 1.0"`, or `assets.py` refuses them.

## In the pipeline

| Library | What it has | How it is fetched | ASSETS key | Blender helper |
| --- | --- | --- | --- | --- |
| [Poly Haven](https://polyhaven.com) | Realistic models, textures, HDRI skies. The main source | Automatic (API) | `models`, `textures`, `hdri` | `model()`, `pbr()`, `night_sky()` |
| [Kenney](https://kenney.nl) | Clean prop kits (city, cars, signs, furniture) | Automatic (site) | `kenney` | `kenney()` |
| [ambientCG](https://ambientcg.com) | 2,000+ realistic materials: skin, metal, wood, fabric, ground | Automatic (`/get?file=<id>_1K-JPG.zip`, served from acg-download.struffelproductions.com) | `ambientcg` | `pbr()` (same map names as Poly Haven) |
| [Quaternius](https://quaternius.com) | Low-poly characters, animals, nature, vehicles | Zip pack: download once, `add-pack` | `packs` | `pack_model()` |
| [KayKit](https://kaylousberg.itch.io) (Kay Lousberg) | Stylized game kits: dungeons, city, blocks, characters (free tiers) | Zip pack: download once, `add-pack` | `packs` | `pack_model()` |

Example kit entry:

```python
ASSETS = {
    "models": ["street_lamp_01"],
    "ambientcg": ["Bricks105", "Facade021A"],
    "packs": {"quaternius/ultimate-nature": ["CommonTree_1", "Rock_1"]},
}
```

Quaternius and KayKit sell on itch.io as "name your own price" (free at $0), and that click-through gives a
short-lived link, so it can't be scripted. Download the zip once (choose $0, "No thanks, just take me to the
downloads"), then:

```
python renderers/blender/assets.py add-pack quaternius/ultimate-nature ~/Downloads/Ultimate\ Nature\ Pack.zip
python renderers/blender/assets.py list            # what the local library holds
python renderers/blender/assets.py search lamp     # Poly Haven ids by word
```

The RunPod renderer starts from an empty cache. For a pack a kit needs there, put the zip somewhere it can
download (CC0 allows re-hosting, e.g. a release asset of this repo) and set its `url` in `packs.json`.

## Checked and worth adding later

| Library | Licence | Notes |
| --- | --- | --- |
| [Smithsonian Open Access 3D](https://3d.si.edu) | CC0 for objects marked CC0 only | Real scanned objects (fossils, the Apollo 11 module, artefacts). Check each object's mark |
| [OpenGameArt](https://opengameart.org) | Mixed; filter to CC0 | Hosts direct-download mirrors of some Quaternius packs |
| [itch.io CC0 assets](https://itch.io/game-assets/assets-cc0) | CC0 per pack | Many small creators; register each pack in `packs.json` after reading its page |

## Not used

| Library | Why |
| --- | --- |
| [Poly Pizza](https://poly.pizza) | Mostly CC-BY (credit required on every video). Its Quaternius models are CC0, but we take those from the source |
| Sketchfab, BlenderKit, CGTrader free | Licence differs per model and is rarely CC0; easy to get wrong at scale |
| NASA 3D Resources | Free, but NASA's media rules bar implied endorsement and logo use; check per model before using |
