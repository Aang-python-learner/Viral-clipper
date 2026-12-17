"use client";
import { useState } from "react";
import { fileUrl } from "@/lib/api";

const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export default function ClipCard({ jobId, clip, rank }) {
  const [copied, setCopied] = useState(false);
  const tone = clip.score >= 85 ? "bg-hot text-white" : clip.score >= 70 ? "bg-gold text-ink" : "bg-raised text-text";
  const ratio = clip.aspect === "1:1" ? "1 / 1" : "9 / 16";

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(clip.title);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  };

  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border border-line bg-panel">
      <div className="relative bg-black" style={{ aspectRatio: ratio }}>
        <video
          src={fileUrl(jobId, clip.video)} poster={fileUrl(jobId, clip.thumbnail)}
          controls playsInline preload="none" className="h-full w-full object-contain"
        />
        <div className={`absolute left-3 top-3 rounded-full px-3 py-1 font-display text-sm font-bold ${tone}`}
             title="Virality score">
          {clip.score}
        </div>
      </div>
      <div className="flex flex-1 flex-col gap-3 p-4">
        <div>
          <p className="text-xs text-mute">Clip {rank} · {mmss(clip.start)}–{mmss(clip.end)} · {Math.round(clip.duration)}s</p>
          <h3 className="mt-1 font-display text-lg font-bold leading-snug">{clip.title}</h3>
        </div>
        {clip.reason && <p className="text-sm text-mute">{clip.reason}</p>}
        <p className="text-xs text-mute">
          {clip.framing === "face" ? "Tracking the speaker" : "Center crop (no face found)"}
        </p>
        <div className="mt-auto flex gap-2 pt-1">
          <a href={fileUrl(jobId, clip.video, true)} download
             className="flex-1 rounded-lg bg-gold py-2 text-center text-sm font-bold text-ink hover:opacity-90">
            Download
          </a>
          <button onClick={copy} className="rounded-lg border border-line px-3 py-2 text-sm hover:bg-raised">
            {copied ? "Copied" : "Copy title"}
          </button>
        </div>
      </div>
    </article>
  );
}
