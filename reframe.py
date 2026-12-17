"""Smart reframing: track the main face and plan a smooth crop window (falls back to center crop)."""
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from . import config

ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080)}


class FaceDetector:
    """MediaPipe face detection when available, OpenCV Haar cascade otherwise.
    detect() returns [(cx, cy, area)] with coordinates normalised to 0..1."""

    def __init__(self):
        self.kind = None
        self._det = None
        try:
            import mediapipe as mp

            if hasattr(mp, "solutions"):  # legacy API (mediapipe < 0.10.2x)
                self._det = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5)
                self.kind = "mediapipe"
            elif Path(config.MEDIAPIPE_FACE_MODEL).exists():  # Tasks API needs a .tflite model file
                from mediapipe.tasks import python as mpp
                from mediapipe.tasks.python import vision

                opts = vision.FaceDetectorOptions(
                    base_options=mpp.BaseOptions(model_asset_path=config.MEDIAPIPE_FACE_MODEL),
                    min_detection_confidence=0.5)
                self._det = vision.FaceDetector.create_from_options(opts)
                self._mp = mp
                self.kind = "mediapipe-tasks"
        except Exception:
            self._det, self.kind = None, None
        if self.kind is None:
            cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            if not cascade.empty():
                self._det, self.kind = cascade, "opencv-haar"

    def detect(self, bgr: np.ndarray) -> list:
        h, w = bgr.shape[:2]
        try:
            if self.kind == "mediapipe":
                res = self._det.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                out = []
                for d in (res.detections or []):
                    b = d.location_data.relative_bounding_box
                    out.append((b.xmin + b.width / 2, b.ymin + b.height / 2, b.width * b.height))
                return out
            if self.kind == "mediapipe-tasks":
                img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                out = []
                for d in self._det.detect(img).detections:
                    b = d.bounding_box
                    out.append(((b.origin_x + b.width / 2) / w, (b.origin_y + b.height / 2) / h, b.width * b.height / (w * h)))
                return out
            if self.kind == "opencv-haar":
                scale = 480 / w if w > 480 else 1.0
                small = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), None, fx=scale, fy=scale)
                faces = self._det.detectMultiScale(small, scaleFactor=1.1, minNeighbors=6, minSize=(30, 30))
                sw, sh = small.shape[1], small.shape[0]
                return [((x + fw / 2) / sw, (y + fh / 2) / sh, fw * fh / (sw * sh)) for (x, y, fw, fh) in faces]
        except Exception:
            return []
        return []


def _smooth(a: np.ndarray, k: int) -> np.ndarray:
    if len(a) < 3 or k < 2:
        return a
    k = min(k, len(a) // 2 * 2 + 1)
    pad = np.pad(a, (k // 2, k // 2), mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")[: len(a)]


def _crop_dims(W: int, H: int, aspect: str):
    tw, th = ASPECTS[aspect]
    ar = tw / th
    if W / H > ar:
        return int(H * ar) // 2 * 2, H
    return W, int(W / ar) // 2 * 2


def plan_crop(src: Path, fps: float, start: float, end: float, aspect: str,
              detector: Optional[FaceDetector] = None, sample_fps: float = 3.0) -> dict:
    """Return {"mode","cw","ch","W","H","xs","ys","face_ratio"}; xs/ys are per-frame crop origins."""
    cap = cv2.VideoCapture(str(src))
    ok, first = cap.read()
    if not ok:
        raise RuntimeError("Couldn't read frames from the video.")
    H, W = first.shape[:2]
    cw, ch = _crop_dims(W, H, aspect)
    n = max(int(round((end - start) * fps)), 1)
    cx0, cy0 = (W - cw) / 2, (H - ch) / 2
    plan = {"mode": "center", "cw": cw, "ch": ch, "W": W, "H": H,
            "xs": np.full(n, cx0), "ys": np.full(n, cy0), "face_ratio": 0.0}
    if cw >= W and ch >= H:  # nothing to crop
        cap.release()
        return plan

    detector = detector or FaceDetector()
    if detector.kind is None:
        cap.release()
        return plan

    times = np.arange(start, end, 1.0 / sample_fps)
    pts, prev = [], None
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000)
        ok, frame = cap.read()
        if not ok:
            pts.append(None)
            continue
        faces = detector.detect(frame)
        if not faces:
            pts.append(None)
            continue
        best = max(faces, key=lambda f: f[2])
        if prev is not None:  # hysteresis: stay on the current speaker unless another face is clearly bigger
            near = min(faces, key=lambda f: abs(f[0] - prev[0]) + abs(f[1] - prev[1]))
            if best[2] < near[2] * 1.6:
                best = near
        prev = best
        pts.append((best[0] * W, best[1] * H))
    cap.release()

    found = [p for p in pts if p is not None]
    plan["face_ratio"] = len(found) / max(len(pts), 1)
    if plan["face_ratio"] < 0.3:  # too unreliable: keep a steady center crop
        return plan

    def series(idx, default):
        arr = np.array([p[idx] if p else np.nan for p in pts], dtype=float)
        good = ~np.isnan(arr)
        arr = np.interp(np.arange(len(arr)), np.flatnonzero(good), arr[good])  # fill gaps / hold ends
        out, cur = [], arr[0]
        for v in arr:  # exponential smoothing + dead-zone to avoid jitter
            if abs(v - cur) > 0.04 * default:
                cur += (v - cur) * 0.4
            out.append(cur)
        return np.array(out)

    tt = np.arange(n) / fps + start
    if cw < W:
        cx = series(0, W)
        xs = np.interp(tt, times[: len(cx)], cx)
        plan["xs"] = np.clip(_smooth(xs, int(fps)) - cw / 2, 0, W - cw)
    if ch < H:
        cy = series(1, H)
        ys = np.interp(tt, times[: len(cy)], cy)
        plan["ys"] = np.clip(_smooth(ys, int(fps)) - ch * 0.45, 0, H - ch)  # slight headroom bias
    plan["mode"] = "face"
    return plan
