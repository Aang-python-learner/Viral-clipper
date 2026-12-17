"""End-to-end pipeline: probe -> transcribe -> find viral moments -> reframe + caption + render."""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import analyze, config
from .captions import build_ass
from .errors import PipelineError
from .media import probe, require_ffmpeg
from .reframe import ASPECTS, FaceDetector, plan_crop
from .render import make_thumbnail, render_clip
from .transcribe import load_transcript, transcribe

ProgressFn = Callable[[str, float, str], None]  # (step, percent 0-100, message)


@dataclass
class Options:
    duration: int = 30
    aspect: str = "9:16"
    caption_style: str = "karaoke"
    num_clips: int = 4
    language: Optional[str] = None
    llm_provider: Optional[str] = None


def validate_options(o: Options) -> Options:
    if o.duration not in (15, 30, 60):
        raise PipelineError("Target duration must be 15, 30 or 60 seconds.", "bad_options")
    if o.aspect not in ASPECTS:
        raise PipelineError("Aspect ratio must be 9:16 or 1:1.", "bad_options")
    o.num_clips = max(1, min(int(o.num_clips), 5))
    return o


def run_pipeline(video: Path, job_dir: Path, options: Options, progress: ProgressFn,
                 transcript_path: Optional[Path] = None) -> dict:
    options = validate_options(options)
    require_ffmpeg()
    analyze.check_llm_config(options.llm_provider)  # fail fast on a missing API key, before any heavy work

    job_dir.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    if info["duration"] < 20:
        raise PipelineError("This video is under 20 seconds, too short to cut clips from.", "too_short")
    if info["duration"] > config.MAX_VIDEO_MINUTES * 60:
        raise PipelineError(f"Videos longer than {config.MAX_VIDEO_MINUTES} minutes aren't supported.", "too_long")

    # 1. transcript
    progress("transcribing", 15, "Transcribing audio")
    if transcript_path:
        transcript = load_transcript(transcript_path)
    else:
        if not info["has_audio"]:
            raise PipelineError("This video has no audio track, so there's nothing to transcribe.", "no_audio")
        transcript = transcribe(video, job_dir, info["duration"], options.language,
                                lambda f, m: progress("transcribing", 15 + 30 * f, m))
    (job_dir / "transcript.json").write_text(json.dumps(transcript))

    # 2. viral moments
    progress("analyzing", 47, "Finding viral moments")
    clips = analyze.find_viral_clips(transcript, info["duration"], options.duration, options.num_clips, options.llm_provider)

    # 3. reframe + captions + render
    detector = FaceDetector()
    out_size = ASPECTS[options.aspect]
    results = []
    for i, c in enumerate(clips, 1):
        base = 55 + 45 * (i - 1) / len(clips)
        span = 45 / len(clips)
        progress("rendering", base, f"Tracking subject for clip {i} of {len(clips)}")
        plan = plan_crop(video, info["fps"], c["start"], c["end"], options.aspect, detector)
        ass = build_ass(transcript["words"], c["start"], c["end"], out_size, options.caption_style, job_dir / f"clip_{i}.ass")
        progress("rendering", base + span * 0.3, f"Rendering clip {i} of {len(clips)}")
        out = job_dir / f"clip_{i}.mp4"
        render_clip(video, info["fps"], info["has_audio"], c["start"], c["end"], plan, ass, options.aspect, out)
        make_thumbnail(out, job_dir / f"clip_{i}.jpg")
        results.append({**c, "id": i, "video": out.name, "thumbnail": f"clip_{i}.jpg",
                        "framing": plan["mode"], "face_ratio": round(plan["face_ratio"], 2),
                        "captions": options.caption_style, "aspect": options.aspect})
        progress("rendering", base + span, f"Finished clip {i} of {len(clips)}")

    # best first
    results.sort(key=lambda r: -r["score"])
    result = {"source_duration": info["duration"], "detector": detector.kind, "llm": options.llm_provider or config.LLM_PROVIDER,
              "clips": results}
    (job_dir / "result.json").write_text(json.dumps(result, indent=2))
    progress("done", 100, "Done")
    return result
