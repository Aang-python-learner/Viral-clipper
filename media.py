"""ffmpeg / ffprobe helpers."""
import json
import shutil
import subprocess
from pathlib import Path

from .errors import PipelineError


def require_ffmpeg() -> None:
    missing = [b for b in ("ffmpeg", "ffprobe") if shutil.which(b) is None]
    if missing:
        raise PipelineError(
            f"{' and '.join(missing)} not found on PATH. Install ffmpeg "
            "(macOS: `brew install ffmpeg`, Ubuntu: `sudo apt install ffmpeg`, "
            "Windows: `winget install ffmpeg`) and restart the server.",
            "ffmpeg_missing",
        )


def probe(path: Path) -> dict:
    """Return width, height, fps, duration, has_audio. Raises PipelineError for unreadable video."""
    require_ffmpeg()
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        raise PipelineError("Timed out reading the video file.", "unsupported_video")
    if out.returncode != 0:
        raise PipelineError(
            "That file couldn't be read as a video. Upload an MP4 or MOV, or try a different file.",
            "unsupported_video",
        )
    info = json.loads(out.stdout or "{}")
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise PipelineError("No video stream found in that file.", "unsupported_video")
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    num, _, den = (video.get("avg_frame_rate") or "30/1").partition("/")
    try:
        fps = float(num) / float(den or 1) or 30.0
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    duration = float(info.get("format", {}).get("duration") or video.get("duration") or 0)
    if duration <= 0:
        raise PipelineError("Couldn't determine the video's duration.", "unsupported_video")
    # Respect display rotation (phone videos): swap dimensions if rotated 90/270.
    w, h = int(video["width"]), int(video["height"])
    rot = 0
    for sd in video.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = abs(int(sd["rotation"])) % 360
    if rot in (90, 270):
        w, h = h, w
    return {"width": w, "height": h, "fps": min(fps, 60.0), "duration": duration,
            "has_audio": has_audio, "rotation": rot}


def run(cmd: list, **kw) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if res.returncode != 0:
        tail = (res.stderr or "").strip().splitlines()[-6:]
        raise PipelineError("ffmpeg failed: " + " | ".join(tail), "ffmpeg_failed")
    return res
