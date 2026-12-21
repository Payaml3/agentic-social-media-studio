"""Install the CC0 "makehuman system assets" pack into MPFB, from Blender in the background (founder 2026-12-20).

The `explainer3d` workflow runs it once on the Mac, after it installs the MPFB extension:

    blender -b --factory-startup -P renderers/blender/install_mpfb.py -- /path/to/makehuman_system_assets_cc0.zip

It does what MPFB's "Load pack from zip file" button does, and exits 1 if MPFB or the pack is not there.
"""
import sys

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
    ok, error, _fixed, _details = assets.install_asset_pack_zip(z, where, "BLOCK")
    print(f"install_mpfb: {z} -> {where}: {'installed' if ok else error}")
    if not ok:
        sys.exit(1)
assets.update_all_asset_lists()
bpy.ops.wm.save_userpref()
sys.exit(0 if people.available() else 1)
