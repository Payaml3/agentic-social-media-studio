"""Install the CC0 "makehuman system assets" pack into MPFB, from Blender in the background (founder 2026-12-20).

The `explainer3d` workflow runs it once on the Mac, after it installs the MPFB extension:

    blender -b --factory-startup -P renderers/blender/install_mpfb.py -- /path/to/makehuman_system_assets_cc0.zip

It does what MPFB's "Load pack from zip file" button does, and exits 1 if MPFB or the pack is not there.
"""
import sys
import zipfile

import bpy

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import people  # noqa: E402

zips = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not people._enable():  # noqa: SLF001
    print("install_mpfb: the MPFB extension is not installed")
    sys.exit(1)
assets = people._mpfb("mpfb.services.assetservice", "AssetService")  # noqa: SLF001
where = people._mpfb("mpfb.services.locationservice", "LocationService").get_user_data()  # noqa: SLF001
for z in zips:
    if hasattr(assets, "install_asset_pack_zip"):  # MPFB from GitHub's main branch
        ok, error, _fixed, _details = assets.install_asset_pack_zip(z, where, "BLOCK")
    else:  # the extension-site build (20261010 on the Mac, 21 Dec): its button just unzips into the user data
        with zipfile.ZipFile(z) as pack:
            pack.extractall(where)
        ok, error = True, None
    print(f"install_mpfb: {z} -> {where}: {'installed' if ok else error}")
    if not ok:
        sys.exit(1)
assets.update_all_asset_lists()
bpy.ops.wm.save_userpref()
if not people.available():
    print("install_mpfb: MPFB loads but the system assets are not found")
    sys.exit(1)
# Smoke test: build one person the way the films do, so an MPFB version change shows here, not mid-film.
body = people.build(sex="female", age=30, hair="bob02", clothes=["female_casualsuit01"])
parts = sorted(o.name for o in bpy.data.objects if o.type == "MESH")
print(f"install_mpfb: test person built: {len(body.data.vertices)} vertices, rig {body.parent and body.parent.name}, "
      f"parts {parts}")
sys.exit(0)
