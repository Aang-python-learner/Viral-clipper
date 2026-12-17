# Clipper: One-Click AI Viral Video Clipper

Upload a long video (or paste a YouTube link) and get 3 to 5 scored, captioned, vertical clips ready for Shorts, TikTok and Reels.

```
backend/   FastAPI + faster-whisper + OpenCV/MediaPipe + ffmpeg + LLM
frontend/  Next.js (App Router) + Tailwind dark dashboard
```

## How it works

1. **Input**: MP4/MOV upload, or a URL downloaded with yt-dlp.
2. **Transcribe**: ffmpeg extracts audio, faster-whisper returns word-level timestamps.
3. **Find moments**: the transcript goes to an LLM (Anthropic, OpenAI or Gemini) which returns the best moments with a 0-100 virality score, a title and a reason. Times are snapped to word boundaries, overlaps are dropped, and long transcripts are chunked.
4. **Reframe**: faces are sampled ~3x per second (MediaPipe, else OpenCV Haar cascade), the dominant speaker is tracked with smoothing and a dead-zone, and the crop window follows. If no reliable face is found it uses a center crop.
5. **Caption + render**: karaoke captions are generated as an ASS file (current word highlighted), cropped frames are piped to ffmpeg, captions are burned in, and the original audio is muxed back.

## 1. Install ffmpeg

```bash
ffmpeg -version          # check first
brew install ffmpeg      # macOS
sudo apt install ffmpeg  # Ubuntu / Debian
winget install ffmpeg    # Windows
```
ffmpeg must include libx264 and libass (default in all the builds above).

## 2. Backend

Requires Python 3.10+.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env                              # then add your API key
```

Set `LLM_PROVIDER` and the matching key in `.env`. Set `LLM_PROVIDER=heuristic` to try everything with no API key (rule-based picker, lower quality).

### Test the pipeline on a local file first

```bash
python cli.py path/to/video.mp4 --duration 30 --aspect 9:16 --caption-style karaoke
# no API key yet:
python cli.py path/to/video.mp4 --llm heuristic
```
Clips, thumbnails, captions (`.ass`) and `result.json` are written to `backend/data/cli/<id>/`. The first run downloads the Whisper model.

Offline smoke test (synthetic video, no network, no API key, no Whisper needed):
```bash
python tests/smoke_test.py
```

### Run the API
```bash
uvicorn app.main:app --reload --port 8000
```

## 3. Frontend

```bash
cd frontend
cp .env.local.example .env.local     # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```
Open http://localhost:3000.

## Configuration

See `.env.example`. Key options: `LLM_PROVIDER`, `*_API_KEY`, `WHISPER_MODEL` (`tiny` fastest, `large-v3` most accurate), `WHISPER_DEVICE` (`cuda` for NVIDIA GPUs), `MAX_UPLOAD_MB`, `CAPTION_FONT`.

## Error handling

Missing API key, missing ffmpeg, invalid or private URLs, unsupported files, videos with no audio or no speech, oversized uploads, LLM auth and rate-limit errors all return a plain-language message. The UI also shows a setup banner on load if the server is misconfigured (`GET /api/health`).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | ffmpeg and API key check |
| POST | `/api/jobs` | multipart: `file` or `url`, `duration` (15/30/60), `aspect` (9:16/1:1), `caption_style` (karaoke/pop/hype/clean), `num_clips` |
| GET | `/api/jobs/{id}` | status, step, progress, result |
| GET | `/api/jobs/{id}/files/{name}?download=true` | clip video or thumbnail |

## Notes and limits

- Jobs run one at a time on a single worker thread. Rendering is CPU heavy. Swap in Celery or RQ for multi-user deployments.
- Face tracking has no scene-cut detection, and multi-speaker switching uses a simple "stay on the current speaker unless another face is much larger" rule.
- The Whisper model, YouTube downloads and LLM calls need internet. Everything else runs locally.
- Only process videos you have the rights to. Check the terms of any platform you download from.
- MediaPipe 0.10.2x+ removed the legacy `solutions` API. If you want MediaPipe detection on a recent version, download `blaze_face_short_range.tflite` to `backend/models/`. Otherwise the OpenCV Haar fallback is used automatically.
