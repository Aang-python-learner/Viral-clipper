const STEPS = [
  { key: "downloading", label: "Downloading" },
  { key: "transcribing", label: "Transcribing" },
  { key: "analyzing", label: "Finding viral moments" },
  { key: "rendering", label: "Rendering clips" },
];

export default function ProgressTracker({ job, uploadPct }) {
  const idx = job ? Math.max(STEPS.findIndex((s) => s.key === job.step), job.step === "done" ? STEPS.length : -1) : -1;
  const uploading = !job && uploadPct != null;
  const pct = job ? job.progress : uploading ? Math.round(uploadPct * 100) : 0;
  const current = uploading ? 0 : job?.step === "queued" ? -1 : idx;

  return (
    <section aria-live="polite" className="rounded-2xl border border-line bg-panel p-6">
      <div className="mb-3 flex items-baseline justify-between">
        <h2 className="font-display text-xl font-bold">
          {uploading ? "Uploading video" : job?.message || "Starting"}
        </h2>
        <span className="tabular-nums text-sm text-mute">{Math.round(pct)}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-ink" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-gold transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      <ol className="mt-6 grid gap-3 sm:grid-cols-4">
        {STEPS.map((s, i) => {
          const done = i < current;
          const active = i === current;
          const skipped = s.key === "downloading" && job?.source === "upload";
          return (
            <li key={s.key} className={`rounded-lg border px-3 py-2 text-sm ${
              active ? "border-gold text-text" : done || skipped ? "border-line text-mute" : "border-line text-mute/50"
            }`}>
              <span className="block font-medium">{s.label}</span>
              <span className="text-xs">
                {skipped ? "Not needed" : done ? "Done" : active ? "In progress" : "Waiting"}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="mt-4 text-sm text-mute">
        Keep this tab open. Long videos can take several minutes, mostly in transcription and rendering.
      </p>
    </section>
  );
}
