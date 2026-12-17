"""Render one clip: crop frames with OpenCV, pipe to ffmpeg, burn captions, mux the original audio."""
import subprocess
from pathlib import Path

import cv2

from .errors import PipelineError
from .media import run
from .reframe import ASPECTS


def render_clip(src: Path, fps: float, has_audio: bool, start: float, end: float, plan: dict,
                ass_path: Path, aspect: str, out_path: Path) -> None:
    tw, th = ASPECTS[aspect]
    cw, ch = plan["cw"], plan["ch"]
    xs, ys = plan["xs"], plan["ys"]
    n = len(xs)
    dur = end - start

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tw}x{th}", "-r", f"{fps:.3f}", "-i", "-"]
    if has_audio:
        cmd += ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src)]
    cmd += ["-map", "0:v"] + (["-map", "1:a"] if has_audio else [])
    cmd += ["-vf", f"ass={ass_path.name}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [str(out_path.resolve())]

    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    err_log = out_path.with_suffix(".log")
    with open(err_log, "wb") as errf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf, cwd=str(ass_path.parent.resolve()))
        last = None
        try:
            for i in range(n):
                ok, frame = cap.read()
                if ok:
                    x, y = int(round(xs[i])), int(round(ys[i]))
                    crop = frame[y:y + ch, x:x + cw]
                    interp = cv2.INTER_AREA if cw > tw else cv2.INTER_CUBIC
                    last = cv2.resize(crop, (tw, th), interpolation=interp)
                elif last is None:
                    break
                proc.stdin.write(last.tobytes())  # repeat the last frame if the source ends early
            proc.stdin.close()
        except BrokenPipeError:
            pass
        finally:
            cap.release()
        code = proc.wait()
    if code != 0 or not out_path.exists():
        tail = err_log.read_text(errors="ignore").strip().splitlines()[-4:]
        raise PipelineError("Rendering failed: " + " | ".join(tail), "render_failed")
    err_log.unlink(missing_ok=True)


def make_thumbnail(video: Path, thumb: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.8", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(thumb)])
