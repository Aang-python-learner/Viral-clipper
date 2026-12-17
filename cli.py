#!/usr/bin/env python3
"""Run the clipper pipeline on a local video file (or URL) without the web server.

    python cli.py talk.mp4 --duration 30 --aspect 9:16 --caption-style karaoke
    python cli.py talk.mp4 --llm heuristic --transcript talk.transcript.json
"""
import argparse
import sys
import uuid
from pathlib import Path

from app import config
from app.errors import PipelineError
from app.pipeline import Options, run_pipeline


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", help="path to a video file, or an http(s) URL")
    p.add_argument("--duration", type=int, default=30, choices=[15, 30, 60])
    p.add_argument("--aspect", default="9:16", choices=["9:16", "1:1"])
    p.add_argument("--caption-style", default="karaoke", choices=["karaoke", "pop", "hype", "clean"])
    p.add_argument("--clips", type=int, default=4)
    p.add_argument("--llm", default=None, help="anthropic | openai | gemini | heuristic (default: LLM_PROVIDER)")
    p.add_argument("--transcript", type=Path, help="skip Whisper and use this transcript JSON")
    p.add_argument("--out", type=Path, default=None, help="output directory")
    a = p.parse_args()

    out = a.out or (config.DATA_DIR / "cli" / uuid.uuid4().hex[:8])

    def progress(step, pct, msg):
        print(f"[{pct:5.1f}%] {step:<12} {msg}", flush=True)

    try:
        src = a.source
        if src.startswith(("http://", "https://")):
            from app.downloader import download_url
            progress("downloading", 0, "Downloading")
            video = download_url(src, out / "download", lambda f, m: progress("downloading", 15 * f, m))
        else:
            video = Path(src)
            if not video.exists():
                raise PipelineError(f"File not found: {video}", "file_not_found")
            if video.suffix.lower() not in config.ALLOWED_EXTENSIONS:
                raise PipelineError(f"Unsupported file type '{video.suffix}'. Use MP4 or MOV.", "unsupported_video")
        res = run_pipeline(video, out, Options(a.duration, a.aspect, a.caption_style, a.clips, None, a.llm), progress, a.transcript)
    except PipelineError as e:
        print(f"\nError: {e.message}", file=sys.stderr)
        return 1

    print(f"\nOutput: {out}")
    for c in res["clips"]:
        print(f"  #{c['id']} score {c['score']:>3}  {c['start']:.1f}s-{c['end']:.1f}s  [{c['framing']}]  {c['title']}\n"
              f"        {c['reason']}  ->  {out / c['video']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
