import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    # Look for .env in backend/ first, then the project root.
    here = Path(__file__).resolve().parent.parent
    load_dotenv(here / ".env")
    load_dotenv(here.parent / ".env")
except ImportError:  # python-dotenv is optional
    pass


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data")).resolve()

# LLM: anthropic | openai | gemini | heuristic (no API key, rule-based picker)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Whisper
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")  # tiny | base | small | medium | large-v3
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")  # auto | cpu | cuda
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "auto")  # int8 on CPU, float16 on GPU

# Limits
MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 2048)
MAX_VIDEO_MINUTES = _int("MAX_VIDEO_MINUTES", 180)
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

# Optional path to a MediaPipe BlazeFace .tflite model (used if the legacy solutions API is absent)
MEDIAPIPE_FACE_MODEL = os.getenv("MEDIAPIPE_FACE_MODEL", str(BASE_DIR / "models" / "blaze_face_short_range.tflite"))
