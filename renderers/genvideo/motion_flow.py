"""Measured motion check: finds things that move on their own, without asking a model.

    from motion_flow import independent_motion
    r = independent_motion("clip.mp4")   # {"moving": bool, "share": 0..1, "biggest": 0..1, "where": [...]}

Vision models judge motion badly from a few frames (Qwen3-VL passed a clip of cars driving backwards).
This uses optical flow instead. For each pair of frames it fits the camera's own move (a homography
from tracked corners), takes it away from the dense flow, and keeps what is left: pixels that move
differently from the camera. Thin, scattered leftovers (rain, sparkle, noise) are removed; a solid,
coherent region that moves on its own in a good share of the clip is an object moving: a car, a
person, a door. Runs on the CPU in a few seconds, so it is free and gives the same answer every time.
"""
import cv2
import numpy as np

WIDTH = 360           # analysis width in pixels
STEP = 4              # compare frame i with frame i + STEP
MIN_RESIDUAL = 1.2    # pixels per STEP that count as moving on its own
MIN_AREA = 0.01       # share of the frame a blob needs to count (rain streaks, splashes are smaller)
MIN_SOLIDITY = 0.6    # a body is compact; ripples on puddles and wet road are ragged
MIN_COHERENCE = 0.6   # the blob moves one way (a car), not every way (noise, flicker)
MIN_SHARE = 0.25
PARALLAX = 0.8      # median track error (px) above which the camera counts as travelling
TEXTURE = 0.0002    # min eigenvalue of the local gradient: below it the flow is a guess      # share of frame pairs with such a blob before the clip counts as moving


def _frames(path):
    cap = cv2.VideoCapture(str(path))
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        h = round(f.shape[0] * WIDTH / f.shape[1])
        out.append(cv2.cvtColor(cv2.resize(f, (WIDTH, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    cap.release()
    return out


def _tracks(a, b):
    pts = cv2.goodFeaturesToTrack(a, maxCorners=600, qualityLevel=0.01, minDistance=6)
    if pts is None or len(pts) < 16:
        return None, None
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None)
    ok = st.ravel() == 1
    return (pts[ok].reshape(-1, 2), nxt[ok].reshape(-1, 2)) if ok.sum() >= 16 else (None, None)


def _static_error(a, b, flow):
    """Per pixel: how far the flow is from what a static scene would do under this camera move.

    A pan, tilt or zoom is one homography. A camera that travels (dolly, truck) also shows parallax,
    which a homography can't explain, so then the test is the epipolar line of a fundamental matrix:
    a static point may slide along its line by any amount (depth), but never off it."""
    h, w = a.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    p = np.stack([xs, ys], -1).reshape(-1, 2)
    q = p + flow.reshape(-1, 2)
    p0, p1 = _tracks(a, b)
    if p0 is None:
        return np.linalg.norm(flow, axis=2)
    # a camera that barely travels is a homography; only real parallax needs the epipolar test (with
    # little travel the epipolar test is degenerate and would excuse a car sliding along its line)
    H, _ = cv2.findHomography(p0, p1, cv2.RANSAC, 2.0)
    if H is not None:
        fit = np.linalg.norm(cv2.perspectiveTransform(p0.reshape(-1, 1, 2), H).reshape(-1, 2) - p1, axis=1)
    if H is not None and np.median(fit) < PARALLAX:
        pred = cv2.perspectiveTransform(p.reshape(-1, 1, 2), H).reshape(-1, 2)
        return np.linalg.norm(q - pred, axis=1).reshape(h, w)
    F, fin = cv2.findFundamentalMat(p0, p1, cv2.FM_RANSAC, 1.0, 0.99)
    if F is None or F.shape != (3, 3):
        return np.linalg.norm(flow, axis=2)
    ph = np.c_[p, np.ones(len(p))]; qh = np.c_[q, np.ones(len(q))]
    Fp = ph @ F.T; Ftq = qh @ F
    num = np.sum(qh * Fp, axis=1) ** 2
    den = Fp[:, 0] ** 2 + Fp[:, 1] ** 2 + Ftq[:, 0] ** 2 + Ftq[:, 1] ** 2 + 1e-9
    return np.sqrt(num / den).reshape(h, w)


def _pair(a, b):
    h, w = a.shape
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, 21, 3, 5, 1.1, 0)
    err = _static_error(a, b, flow)
    # flow is only trustworthy where there is texture: flat sky or road reads as 'not moving'
    textured = cv2.cornerMinEigenVal(a, 5) > TEXTURE
    floor = max(MIN_RESIDUAL, 4 * float(np.median(err[textured]))) if textured.any() else MIN_RESIDUAL
    mask = ((err > floor) & textured).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    blobs = []
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA] / (h * w)
        if area < MIN_AREA:
            continue
        cs, _ = cv2.findContours((lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        c = max(cs, key=cv2.contourArea)
        if cv2.contourArea(c) / max(cv2.contourArea(cv2.convexHull(c)), 1) < MIN_SOLIDITY:
            continue
        v = flow[lab == i]
        v = v - np.median(flow[mask == 0], axis=0)  # relative to the scene around it
        coherence = np.linalg.norm(v.mean(0)) / (np.linalg.norm(v, axis=1).mean() + 1e-6)
        if coherence >= MIN_COHERENCE:
            x, y, bw, bh = stats[i, :4]
            blobs.append({"area": round(float(area), 4), "coherence": round(float(coherence), 2),
                          "box": [round(x / w, 2), round(y / h, 2), round(bw / w, 2), round(bh / h, 2)],
                          "dir": [round(float(c), 1) for c in v.mean(0)]})
    return blobs


def independent_motion(path):
    fr = _frames(path)
    pairs = [_pair(fr[i], fr[i + STEP]) for i in range(0, len(fr) - STEP, STEP)]
    hits = [p for p in pairs if p]
    share = len(hits) / max(len(pairs), 1)
    biggest = max((b["area"] for p in hits for b in p), default=0.0)
    where = sorted((b for p in hits for b in p), key=lambda b: -b["area"])[:3]
    return {"moving": share >= MIN_SHARE, "share": round(share, 2), "biggest": round(biggest, 3), "where": where}


if __name__ == "__main__":
    import json
    import sys
    for p in sys.argv[1:]:
        print(p, json.dumps(independent_motion(p)))
