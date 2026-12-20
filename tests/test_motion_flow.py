"""The measured motion check must flag the two known-bad clips and pass a still scene."""
import sys
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
GEN = Path(__file__).resolve().parents[1] / "renderers" / "genvideo"
sys.path.insert(0, str(GEN))
from motion_flow import independent_motion  # noqa: E402


@pytest.mark.parametrize("clip", ["bad-backwards-cars.mp4", "bad-stranger.mp4"])
def test_flags_known_bad_clips(clip):
    assert independent_motion(GEN / "fixtures" / clip)["moving"]


def test_still_scene_passes(tmp_path):
    import numpy as np
    rng = np.random.default_rng(1)
    base = (rng.random((720, 1440)) * 255).astype("uint8")
    base = cv2.GaussianBlur(base, (0, 0), 2)
    out = tmp_path / "pan.mp4"
    vw = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), 24, (400, 720))
    for i in range(48):  # a slow camera pan over a still scene
        vw.write(cv2.cvtColor(base[:, 100 + i * 2:500 + i * 2], cv2.COLOR_GRAY2BGR))
    vw.release()
    assert not independent_motion(out)["moving"]
