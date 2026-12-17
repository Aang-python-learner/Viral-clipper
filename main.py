"""FastAPI server.  Run:  uvicorn app.main:app --reload --port 8000"""
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import analyze, config
from .downloader import validate_url
from .errors import PipelineError
from .jobs import create_job, get_job, job_dir
from .media import require_ffmpeg
from .pipeline import Options, validate_options

app = FastAPI(title="Viral Clipper API")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
config.DATA_DIR.mkdir(parents=True, exist_ok=True)


def _err(e: PipelineError, status: int = 400):
    raise HTTPException(status_code=status, detail={"message": e.message, "code": e.code})


@app.get("/api/health")
def health():
    """Tells the UI up front whether the server is configured correctly."""
    problems = []
    try:
        require_ffmpeg()
    except PipelineError as e:
        problems.append(e.message)
    try:
        analyze.check_llm_config()
    except PipelineError as e:
        problems.append(e.message)
    return {"ok": not problems, "problems": problems, "llm": config.LLM_PROVIDER,
            "max_upload_mb": config.MAX_UPLOAD_MB}


@app.post("/api/jobs")
async def create(
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
    duration: int = Form(30),
    aspect: str = Form("9:16"),
    caption_style: str = Form("karaoke"),
    num_clips: int = Form(4),
):
    try:
        options = validate_options(Options(duration=duration, aspect=aspect, caption_style=caption_style, num_clips=num_clips))
        require_ffmpeg()
        analyze.check_llm_config()  # fail before accepting a big upload
        if not file and not (url and url.strip()):
            raise PipelineError("Upload a video or paste a YouTube URL.", "no_input")
        if file and url and url.strip():
            url = None  # an uploaded file wins
        if url:
            url = validate_url(url)
    except PipelineError as e:
        _err(e)

    job_id = uuid.uuid4().hex[:12]
    upload_path = None
    if file:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in config.ALLOWED_EXTENSIONS:
            _err(PipelineError(f"Unsupported file type '{ext or 'unknown'}'. Upload an MP4 or MOV.", "unsupported_video"))
        d = job_dir(job_id)
        d.mkdir(parents=True, exist_ok=True)
        upload_path = d / f"source{ext}"
        limit, written = config.MAX_UPLOAD_MB * 1024 * 1024, 0
        with open(upload_path, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > limit:
                    out.close()
                    shutil.rmtree(d, ignore_errors=True)
                    _err(PipelineError(f"File is larger than the {config.MAX_UPLOAD_MB} MB limit.", "too_large"), 413)
                out.write(chunk)
    job = create_job(options, upload_path, url, job_id)
    return {"job_id": job["id"]}


@app.get("/api/jobs/{job_id}")
def status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, {"message": "Job not found.", "code": "not_found"})
    return job


@app.get("/api/jobs/{job_id}/files/{name}")
def file(job_id: str, name: str, download: bool = False):
    job = get_job(job_id)
    if not job or not job.get("result"):
        raise HTTPException(404, {"message": "File not found.", "code": "not_found"})
    allowed = {c["video"] for c in job["result"]["clips"]} | {c["thumbnail"] for c in job["result"]["clips"]}
    if name not in allowed:  # whitelist: no path traversal
        raise HTTPException(404, {"message": "File not found.", "code": "not_found"})
    path = job_dir(job_id) / name
    if not path.exists():
        raise HTTPException(404, {"message": "File not found.", "code": "not_found"})
    media = "video/mp4" if name.endswith(".mp4") else "image/jpeg"
    return FileResponse(path, media_type=media, filename=name if download else None)
