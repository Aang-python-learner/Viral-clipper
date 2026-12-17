"""Tiny job store: in-memory + persisted to data/jobs/<id>/job.json, one worker thread (rendering is CPU heavy)."""
import json
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from . import config
from .downloader import download_url
from .errors import PipelineError
from .pipeline import Options, run_pipeline

STEPS = ["downloading", "transcribing", "analyzing", "rendering"]
_executor = ThreadPoolExecutor(max_workers=1)
_lock = threading.Lock()
_jobs: dict = {}


def job_dir(job_id: str) -> Path:
    return config.DATA_DIR / "jobs" / job_id


def _save(job: dict) -> None:
    (job_dir(job["id"]) / "job.json").write_text(json.dumps(job))


def _update(job: dict, **kw) -> None:
    with _lock:
        job.update(kw, updated_at=time.time())
        _save(job)


def get_job(job_id: str) -> Optional[dict]:
    if job_id in _jobs:
        return _jobs[job_id]
    f = job_dir(job_id) / "job.json"  # survive server restarts
    if f.exists():
        _jobs[job_id] = json.loads(f.read_text())
        return _jobs[job_id]
    return None


def create_job(options: Options, upload_path: Optional[Path], url: Optional[str], job_id: str) -> dict:
    job = {"id": job_id, "status": "queued", "step": "queued", "progress": 0, "message": "Queued",
           "error": None, "error_code": None, "result": None, "options": options.__dict__,
           "source": "upload" if upload_path else "url", "created_at": time.time(), "updated_at": time.time()}
    _jobs[job_id] = job
    _save(job)
    _executor.submit(_run, job, options, upload_path, url)
    return job


def _run(job: dict, options: Options, upload_path: Optional[Path], url: Optional[str]) -> None:
    d = job_dir(job["id"])
    try:
        _update(job, status="running")
        if url:
            _update(job, step="downloading", progress=0, message="Downloading video")
            video = download_url(url, d / "download",
                                 lambda f, m: _update(job, step="downloading", progress=round(14 * f, 1), message=m))
        else:
            video = upload_path

        def progress(step, pct, msg):
            _update(job, step=step, progress=round(pct, 1), message=msg)

        result = run_pipeline(video, d, options, progress)
        _update(job, status="done", step="done", progress=100, message="Done", result=result)
    except PipelineError as e:
        _update(job, status="error", error=e.message, error_code=e.code, message=e.message)
    except Exception as e:  # unexpected: log it, show a safe message
        traceback.print_exc()
        _update(job, status="error", error="Something went wrong while processing this video. Check the server logs.",
                error_code="internal", message=str(e)[:200])
