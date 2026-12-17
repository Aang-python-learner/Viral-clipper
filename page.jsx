"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import SourcePanel from "@/components/SourcePanel";
import ProgressTracker from "@/components/ProgressTracker";
import ClipCard from "@/components/ClipCard";
import { createJob, getHealth, getJob } from "@/lib/api";

export default function Home() {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState("");
  const [uploadPct, setUploadPct] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const timer = useRef(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() =>
      setHealthError("Can't reach the backend. Start it with `uvicorn app.main:app --port 8000` in backend/."));
  }, []);

  const poll = useCallback(async (id) => {
    try {
      const j = await getJob(id);
      setJob(j);
      if (j.status === "done") return;
      if (j.status === "error") return setError(j.error || "Processing failed.");
      timer.current = setTimeout(() => poll(id), 1000);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => () => clearTimeout(timer.current), []);

  const start = async ({ file, url, duration, aspect, caption }) => {
    clearTimeout(timer.current);
    setError(""); setJob(null); setJobId(null); setUploadPct(0);
    const fd = new FormData();
    if (file) fd.append("file", file);
    else fd.append("url", url);
    fd.append("duration", duration);
    fd.append("aspect", aspect);
    fd.append("caption_style", caption);
    try {
      const { job_id } = await createJob(fd, setUploadPct);
      setUploadPct(null);
      setJobId(job_id);
      poll(job_id);
    } catch (e) {
      setUploadPct(null);
      setError(e.message);
    }
  };

  const running = uploadPct != null || (jobId && job?.status !== "done" && job?.status !== "error" && !error);
  const clips = job?.status === "done" ? job.result?.clips || [] : [];
  const problems = health && !health.ok ? health.problems : [];

  return (
    <main className="mx-auto max-w-6xl px-5 py-10">
      <header className="mb-10 max-w-2xl">
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          Your best 30 seconds, already cut.
        </h1>
        <p className="mt-3 text-lg text-mute">
          Drop in a long video. Clipper finds the moments worth posting, scores them, reframes to vertical and burns in captions.
        </p>
      </header>

      {(problems.length > 0 || healthError) && (
        <div role="alert" className="mb-6 rounded-xl border border-hot/60 bg-hot/10 p-4 text-sm">
          <p className="font-medium">Setup needed</p>
          <ul className="mt-1 list-disc pl-5 text-mute">
            {healthError ? <li>{healthError}</li> : problems.map((p) => <li key={p}>{p}</li>)}
          </ul>
        </div>
      )}

      <div className="grid gap-8 lg:grid-cols-[360px_1fr]">
        <div className="lg:sticky lg:top-6 lg:self-start">
          <SourcePanel busy={!!running} onSubmit={start} />
        </div>

        <div className="space-y-6">
          {error && (
            <div role="alert" className="rounded-xl border border-hot/60 bg-hot/10 p-4">
              <p className="font-medium">Couldn't finish this one</p>
              <p className="mt-1 text-sm text-mute">{error}</p>
            </div>
          )}

          {running && <ProgressTracker job={job} uploadPct={uploadPct} />}

          {clips.length > 0 && (
            <section>
              <h2 className="mb-4 font-display text-2xl font-bold">
                {clips.length} clip{clips.length > 1 ? "s" : ""} ready, best first
              </h2>
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {clips.map((c, i) => <ClipCard key={c.id} jobId={jobId} clip={c} rank={i + 1} />)}
              </div>
            </section>
          )}

          {!running && !error && clips.length === 0 && (
            <div className="rounded-2xl border border-dashed border-line p-10 text-mute">
              <p className="font-display text-lg font-bold text-text">No clips yet</p>
              <p className="mt-1 max-w-md text-sm">
                Add a video on the left. You'll get 3 to 5 clips, each with a virality score, a suggested title and a download button.
              </p>
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
