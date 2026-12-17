"""Offline smoke test: synthetic 16:9 video + transcript -> full pipeline (heuristic picker, no network).

    python tests/smoke_test.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.media import probe
from app.pipeline import Options, run_pipeline
from app.reframe import plan_crop

TEXT = ("Nobody tells you the biggest mistake people make with money. Why do most people stay broke? "
        "Because they never learn this one simple rule! Here is the secret that changed everything for me. "
        "I saved 1000 dollars in thirty days and it was insane. Stop spending on things you do not need. "
        "Seriously, the truth is that small habits always win over time. ").split()


def make_video(path: Path, seconds: int = 75):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)


def make_transcript(path: Path, seconds: int = 75):
    words, t, i = [], 0.5, 0
    while t < seconds - 1:
        w = TEXT[i % len(TEXT)]
        d = 0.28 + 0.03 * (len(w) % 5)
        words.append({"w": w, "start": round(t, 2), "end": round(t + d, 2)})
        t += d + (0.45 if w.endswith((".", "?", "!")) else 0.05)
        i += 1
    path.write_text(json.dumps({"language": "en", "words": words}))


class FakeDetector:
    """A 'face' that drifts from left to right so we can check the crop follows it."""
    kind = "fake"

    def __init__(self):
        self.i = 0

    def detect(self, frame):
        self.i += 1
        return [(0.25 + 0.01 * self.i, 0.4, 0.05)]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="clipper_smoke_"))
    video, tr = tmp / "sample.mp4", tmp / "sample.transcript.json"
    make_video(video)
    make_transcript(tr)

    # 1. face-tracking crop follows a moving subject
    plan = plan_crop(video, 30, 5, 25, "9:16", FakeDetector())
    assert plan["mode"] == "face", plan["mode"]
    assert plan["xs"][-1] > plan["xs"][0] + 100, "crop should pan right with the subject"
    print(f"ok  face tracking: crop x moved {plan['xs'][0]:.0f} -> {plan['xs'][-1]:.0f}")

    # 2. full pipeline
    log = []
    res = run_pipeline(video, tmp / "job", Options(duration=15, aspect="9:16", num_clips=3, llm_provider="heuristic"),
                       lambda s, p, m: log.append((s, p, m)), transcript_path=tr)
    steps = [s for s, _, _ in log]
    assert steps[0] == "transcribing" and "analyzing" in steps and "rendering" in steps and steps[-1] == "done"
    assert len(res["clips"]) >= 2
    for c in res["clips"]:
        info = probe(tmp / "job" / c["video"])
        assert (info["width"], info["height"]) == (1080, 1920), info
        assert info["has_audio"]
        assert abs(info["duration"] - c["duration"]) < 0.6, (info["duration"], c["duration"])
        assert (tmp / "job" / c["thumbnail"]).stat().st_size > 1000
        print(f"ok  clip {c['id']}: {c['start']}-{c['end']}s score={c['score']} [{c['framing']}] {c['title']!r}")

    # 3. square output + graceful errors
    sq = run_pipeline(video, tmp / "job_sq", Options(duration=15, aspect="1:1", num_clips=1, caption_style="hype",
                                                      llm_provider="heuristic"), lambda *a: None, transcript_path=tr)
    i = probe(tmp / "job_sq" / sq["clips"][0]["video"])
    assert (i["width"], i["height"]) == (1080, 1080)
    print("ok  1:1 square output")

    from app.errors import PipelineError
    for label, fn in [
        ("missing API key", lambda: run_pipeline(video, tmp / "e1", Options(llm_provider="anthropic"), lambda *a: None, tr)),
        ("not a video", lambda: run_pipeline(tr, tmp / "e2", Options(llm_provider="heuristic"), lambda *a: None, tr)),
    ]:
        try:
            fn()
            raise SystemExit(f"FAIL: expected error for {label}")
        except PipelineError as e:
            print(f"ok  error handled ({label}): {e.message[:70]}")
    print(f"\nAll smoke tests passed. Output in {tmp}")


if __name__ == "__main__":
    main()
