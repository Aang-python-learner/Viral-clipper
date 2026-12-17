"""Video input: validate and download URLs with yt-dlp."""
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

from .errors import PipelineError


def validate_url(url: str) -> str:
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
        raise PipelineError("That doesn't look like a valid URL. Paste a full link starting with https://", "invalid_url")
    return url


def download_url(url: str, dest_dir: Path, on_progress: Optional[Callable[[float, str], None]] = None) -> Path:
    url = validate_url(url)
    try:
        import yt_dlp
        from yt_dlp.utils import DownloadError
    except ImportError:
        raise PipelineError("yt-dlp isn't installed. Run `pip install -r requirements.txt` in backend/.", "dependency_missing")

    dest_dir.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if on_progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                on_progress(min(d.get("downloaded_bytes", 0) / total, 1.0), "Downloading video")

    opts = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info and info.get("is_live"):
                raise PipelineError("Live streams can't be clipped. Try again once the stream has ended.", "invalid_url")
    except DownloadError as e:
        msg = str(e).lower()
        if "private" in msg or "sign in" in msg or "login" in msg:
            raise PipelineError("That video is private or requires sign-in, so it can't be downloaded.", "download_failed")
        if "unsupported url" in msg:
            raise PipelineError("That site isn't supported. Try a YouTube link or upload the file directly.", "invalid_url")
        raise PipelineError("Couldn't download that URL. Check the link is public and try again.", "download_failed")

    files = sorted(dest_dir.glob("source.*"), key=lambda p: p.stat().st_size, reverse=True)
    files = [f for f in files if f.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not files:
        raise PipelineError("The download finished but no video file was produced.", "download_failed")
    return files[0]
