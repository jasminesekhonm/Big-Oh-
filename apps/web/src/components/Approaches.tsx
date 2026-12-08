"use client";

import { useId, useState } from "react";
import type { Approach } from "@/lib/api";

/** One tab per approach, worst to best; opens on the best one. */
export function Approaches({ approaches }: { approaches: Approach[] }) {
  const [selected, setSelected] = useState(approaches.length - 1);
  const [copied, setCopied] = useState(false);
  const base = useId();
  const a = approaches[selected];
  if (!a) return null;
  const best = selected === approaches.length - 1;

  function onKey(e: React.KeyboardEvent) {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (selected + step + approaches.length) % approaches.length;
    setSelected(next);
    document.getElementById(`${base}-tab-${next}`)?.focus();
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(a!.code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard blocked: the code is still selectable
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" aria-label="Approaches" className="flex flex-wrap gap-1" onKeyDown={onKey}>
        {approaches.map((ap, i) => (
          <button
            key={ap.name}
            id={`${base}-tab-${i}`}
            role="tab"
            type="button"
            aria-selected={i === selected}
            aria-controls={`${base}-panel`}
            tabIndex={i === selected ? 0 : -1}
            onClick={() => setSelected(i)}
            className={`rounded-lg px-3 py-1.5 text-sm transition ${
              i === selected ? "bg-surface text-ink ring-1 ring-outline" : "text-muted hover:text-ink"
            }`}
          >
            <span className="font-mono text-xs text-muted">{i + 1}</span> {ap.name}
          </button>
        ))}
      </div>

      <div
        id={`${base}-panel`}
        role="tabpanel"
        aria-labelledby={`${base}-tab-${selected}`}
        className="flex flex-col gap-4"
      >
        <p className="text-ink">{a.idea}</p>
        <dl className="grid grid-cols-2 gap-3">
          <Cost label="Time" big_o={a.time.big_o} why={a.time.why} good={best} />
          <Cost label="Space" big_o={a.space.big_o} why={a.space.why} good={best} />
        </dl>
        {a.bottleneck && (
          <p className="rounded-lg border border-bad/40 bg-bad/10 px-4 py-3 text-sm">
            <span className="font-semibold text-bad">Bottleneck: </span>
            {a.bottleneck}
          </p>
        )}
        <div className="overflow-hidden rounded-xl border border-outline/70 bg-surface">
          <div className="flex items-center justify-between border-b border-outline/60 px-4 py-2">
            <span className="text-xs text-muted">Python</span>
            <button
              type="button"
              onClick={copy}
              className="rounded-md px-2 py-0.5 text-xs text-muted hover:bg-bg hover:text-ink"
            >
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <pre className="overflow-x-auto p-4 text-[13px] leading-relaxed">
            <code className="font-mono">{a.code}</code>
          </pre>
        </div>
      </div>
    </div>
  );
}

function Cost({ label, big_o, why, good }: { label: string; big_o: string; why: string; good: boolean }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg border border-outline/70 p-3">
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      {/* Sans, not mono: JetBrains Mono's O reads as a zero. */}
      <dd className={`text-lg font-semibold ${good ? "text-good" : "text-data"}`}>{big_o}</dd>
      <dd className="text-xs text-muted">{why}</dd>
    </div>
  );
}
