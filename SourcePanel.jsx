"use client";
import { useRef, useState } from "react";

const DURATIONS = [15, 30, 60];
const ASPECTS = [
  { v: "9:16", label: "9:16 vertical" },
  { v: "1:1", label: "1:1 square" },
];
const CAPTIONS = [
  { v: "karaoke", label: "Karaoke" },
  { v: "pop", label: "Pop" },
  { v: "hype", label: "Boxed" },
  { v: "clean", label: "Clean" },
];

function Segmented({ label, value, onChange, options }) {
  return (
    <fieldset>
      <legend className="mb-2 text-sm text-mute">{label}</legend>
      <div className="flex gap-1 rounded-lg bg-ink p-1">
        {options.map((o) => (
          <button
            key={o.v}
            type="button"
            onClick={() => onChange(o.v)}
            aria-pressed={value === o.v}
            className={`flex-1 rounded-md px-2 py-1.5 text-sm transition-colors ${
              value === o.v ? "bg-raised text-text" : "text-mute hover:text-text"
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export default function SourcePanel({ busy, onSubmit }) {
  const [mode, setMode] = useState("upload");
  const [file, setFile] = useState(null);
  const [url, setUrl] = useState("");
  const [drag, setDrag] = useState(false);
  const [duration, setDuration] = useState(30);
  const [aspect, setAspect] = useState("9:16");
  const [caption, setCaption] = useState("karaoke");
  const [localError, setLocalError] = useState("");
  const inputRef = useRef(null);

  const pick = (f) => {
    setLocalError("");
    if (!f) return;
    if (!/\.(mp4|mov|m4v|mkv|webm)$/i.test(f.name)) {
      setFile(null);
      setLocalError("That file type isn't supported. Choose an MP4 or MOV.");
      return;
    }
    setFile(f);
  };

  const submit = (e) => {
    e.preventDefault();
    setLocalError("");
    if (mode === "upload" && !file) return setLocalError("Choose a video file first.");
    if (mode === "url" && !/^https?:\/\/\S+\.\S+/.test(url.trim())) return setLocalError("Paste a full link, starting with https://");
    onSubmit({ file: mode === "upload" ? file : null, url: mode === "url" ? url.trim() : "", duration, aspect, caption });
  };

  const size = file ? (file.size / 1024 / 1024).toFixed(file.size > 1e8 ? 0 : 1) + " MB" : "";

  return (
    <form onSubmit={submit} className="space-y-6 rounded-2xl border border-line bg-panel p-5">
      <div role="tablist" className="flex gap-6 border-b border-line">
        {[["upload", "Upload file"], ["url", "YouTube link"]].map(([k, l]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={mode === k}
            onClick={() => { setMode(k); setLocalError(""); }}
            className={`-mb-px border-b-2 pb-3 text-sm font-medium transition-colors ${
              mode === k ? "border-gold text-text" : "border-transparent text-mute hover:text-text"
            }`}
          >
            {l}
          </button>
        ))}
      </div>

      {mode === "upload" ? (
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
          role="button"
          tabIndex={0}
          className={`flex h-40 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 text-center transition-colors ${
            drag ? "border-gold bg-raised" : "border-line hover:border-mute"
          }`}
        >
          <input ref={inputRef} type="file" accept=".mp4,.mov,.m4v,.mkv,.webm,video/*" className="hidden"
                 onChange={(e) => pick(e.target.files?.[0])} />
          {file ? (
            <>
              <p className="max-w-full truncate font-medium">{file.name}</p>
              <p className="mt-1 text-sm text-mute">{size}. Click to replace.</p>
            </>
          ) : (
            <>
              <p className="font-medium">Drop a video here</p>
              <p className="mt-1 text-sm text-mute">MP4 or MOV, or click to browse</p>
            </>
          )}
        </div>
      ) : (
        <div>
          <label htmlFor="url" className="mb-2 block text-sm text-mute">Video link</label>
          <input
            id="url" type="url" value={url} onChange={(e) => setUrl(e.target.value)}
            placeholder="https://www.youtube.com/watch?v=..."
            className="w-full rounded-lg border border-line bg-ink px-3 py-2.5 text-sm placeholder:text-mute/60"
          />
        </div>
      )}

      <div className="space-y-4">
        <Segmented label="Clip length" value={duration} onChange={setDuration}
                   options={DURATIONS.map((d) => ({ v: d, label: `${d}s` }))} />
        <Segmented label="Format" value={aspect} onChange={setAspect} options={ASPECTS} />
        <Segmented label="Caption style" value={caption} onChange={setCaption} options={CAPTIONS} />
      </div>

      {localError && <p role="alert" className="text-sm text-hot">{localError}</p>}

      <button
        type="submit" disabled={busy}
        className="w-full rounded-xl bg-gold py-3 font-display text-base font-bold text-ink transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {busy ? "Working…" : "Find viral clips"}
      </button>
    </form>
  );
}
