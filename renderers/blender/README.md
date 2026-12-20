# 3D scenes (Blender)

Cinematic 3D shots for script beats, built from code in Blender: a **kit** (a reusable world), a **focus**
(a named place in it), a **move** (how the camera travels) and **props** (the story object). The scriptwriter
picks them per beat from the story; nothing here is AI-generated, so a shot costs only GPU time.

## In a script beat

```json
{"text": "Every QR code has three big squares.",
 "scene": {"kind": "3d", "mascot": "none",
           "shot": {"kit": "street", "focus": "shop_window", "move": "glide_in",
                    "props": [{"type": "qr", "data": "ODD SIGNAL", "glow": [0.6, 0.75]}]}}}
```

`seconds` is filled from the beat's words. The mascot and the captions are drawn on top by `renderers/mascot-ar`.

| Kits (`kits/`) | Anchors (focus) | For |
| --- | --- | --- |
| `street` | `shop_window`, `street`, `lamp`, `pavement` | city, traffic, signals, shops, phones outdoors |
| `desk` | `desk`, `box_top` | small objects up close: gadgets, codes, batteries |

Moves (`moves.py`): `glide_in`, `push_in`, `orbit`, `crane_down`, `pan_across`.
Props (`props.py`): `qr` (finder squares light up at `glow`), `text`.

A new topic that fits no kit gets a new kit (one file with `ASSETS`, `ANCHORS`, `build`), built once and reused.

## Look

Night, rain-wet surfaces, warm practical lights against a cool sky, fog for depth, bloom on lights, motion blur,
shallow depth of field, AgX colour. Reference: rich, busy worlds (storefronts, cars, signs), never a lone box.

## Commands

```
python renderers/blender/assets.py street desk            # fetch CC0 assets (Poly Haven, Kenney, ambientCG, packs) into data/cache/3d
python renderers/blender/assets.py list                   # what the local library holds
python -m channelkit render3d <id> --backend local --preview   # 3 small stills per shot: check light and framing
python -m channelkit render3d <id> --backend runpod        # full render on a rented RTX 4090 (GitHub Actions: render3d)
```

Local needs a Python with `pip install -r renderers/blender/requirements.txt` (set `BLENDER_PYTHON`). On this
repo's cloud CPU a 1080p frame takes about 25 s; on an RTX 4090 about 1 to 2 s.

## Assets and licences

Every model, texture and sky is CC0 1.0: [Poly Haven](https://polyhaven.com) (models, textures, skies), [Kenney](https://kenney.nl)
(cars, signals, signs), [ambientCG](https://ambientcg.com) (materials) and the zip packs in `packs.json`
([Quaternius](https://quaternius.com), [KayKit](https://kaylousberg.itch.io)). Each is listed in `data/cache/3d/LICENSES.json`
when fetched. Nothing is committed. Sources, what each has and how to add a pack: `docs/3d-libraries.md`.
