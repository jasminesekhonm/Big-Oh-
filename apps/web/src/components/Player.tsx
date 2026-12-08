"use client";

import { useRef, useState } from "react";
import { formatTime, type Chapter } from "@/lib/api";

export function Player({ src, chapters, title }: { src: string; chapters: Chapter[]; title: string }) {
  const video = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0);
  const current = chapters.findLastIndex((c) => time >= c.start - 0.05);

  function seek(c: Chapter) {
    const v = video.current;
    if (!v) return;
    v.currentTime = c.start;
    void v.play().catch(() => {});
  }

  return (
    <div className="flex flex-col gap-4">
      <video
        ref={video}
        src={src}
        controls
        playsInline
        preload="metadata"
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        className="aspect-video w-full rounded-xl border border-outline/70 bg-black"
        aria-label={`Animated explainer: ${title}`}
      />
      {chapters.length > 0 && (
        <nav aria-label="Chapters">
          <ol className="flex flex-wrap gap-2">
            {chapters.map((c, i) => (
              <li key={`${c.start}-${c.title}`}>
                <button
                  type="button"
                  onClick={() => seek(c)}
                  aria-current={i === current ? "true" : undefined}
                  className={`flex items-baseline gap-2 rounded-lg border px-3 py-1.5 text-sm transition ${
                    i === current
                      ? "border-active/80 bg-active/10 text-ink"
                      : "border-outline/70 text-muted hover:border-outline hover:text-ink"
                  }`}
                >
                  <span className="font-mono text-xs text-muted">{formatTime(c.start)}</span>
                  {c.title}
                </button>
              </li>
            ))}
          </ol>
        </nav>
      )}
    </div>
  );
}
