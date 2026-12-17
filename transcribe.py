"""Audio extraction + word-level transcription with faster-whisper."""
import json
from pathlib import Path
from typing import Callable, Optional

from . import config
from .errors import PipelineError
from .media import run


def extract_audio(video: Path, wav_path: Path) -> Path:
    run(["ffmpeg", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path)])
    return wav_path


def load_transcript(path: Path) -> dict:
    """Load a transcript JSON: {"words":[{"w","start","end"}], "segments":[{"text","start","end"}]}.
    If segments are missing they are derived from the words."""
    try:
        data = json.loads(Path(path).read_text())
        words = [{"w": str(w["w"]), "start": float(w["start"]), "end": float(w["end"])} for w in data["words"]]
    except (OSError, ValueError, KeyError, TypeError):
        raise PipelineError("Transcript file is invalid. Expected JSON with a `words` list of {w,start,end}.", "bad_transcript")
    if not words:
        raise PipelineError("The transcript contains no words.", "no_speech")
    segments = data.get("segments") or segments_from_words(words)
    return {"language": data.get("language", "en"), "words": words, "segments": segments}


def segments_from_words(words: list, max_gap: float = 0.7, max_len: float = 8.0) -> list:
    segs, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > max_gap or w["end"] - cur[0]["start"] > max_len
                    or cur[-1]["w"].rstrip().endswith((".", "?", "!"))):
            segs.append(cur)
            cur = []
        cur.append(w)
    if cur:
        segs.append(cur)
    return [{"text": " ".join(x["w"].strip() for x in s), "start": s[0]["start"], "end": s[-1]["end"]} for s in segs]


def transcribe(video: Path, work_dir: Path, duration: float, language: Optional[str] = None,
               on_progress: Optional[Callable[[float, str], None]] = None) -> dict:
    cache = work_dir / "transcript.json"
    if cache.exists():
        return load_transcript(cache)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise PipelineError("faster-whisper isn't installed. Run `pip install -r requirements.txt` in backend/.", "dependency_missing")

    if on_progress:
        on_progress(0.0, "Extracting audio")
    wav = extract_audio(video, work_dir / "audio.wav")

    if on_progress:
        on_progress(0.05, f"Loading Whisper model '{config.WHISPER_MODEL}' (first run downloads it)")
    try:
        model = WhisperModel(config.WHISPER_MODEL, device=config.WHISPER_DEVICE, compute_type=config.WHISPER_COMPUTE_TYPE)
    except Exception as e:  # model download / CUDA problems
        raise PipelineError(f"Couldn't load the Whisper model: {e}", "whisper_failed")

    segments_iter, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=True,
                                           language=language or None, beam_size=1)
    words, segments = [], []
    for seg in segments_iter:
        segments.append({"text": seg.text.strip(), "start": float(seg.start), "end": float(seg.end)})
        for w in (seg.words or []):
            words.append({"w": w.word.strip(), "start": float(w.start), "end": float(w.end)})
        if on_progress and duration:
            on_progress(0.1 + 0.9 * min(seg.end / duration, 1.0), "Transcribing")

    words = [w for w in words if w["w"]]
    if len(words) < 5:
        raise PipelineError("No speech detected in this video, so there's nothing to clip. Try a video with talking.", "no_speech")

    data = {"language": info.language, "words": words, "segments": segments}
    cache.write_text(json.dumps(data))
    return data
