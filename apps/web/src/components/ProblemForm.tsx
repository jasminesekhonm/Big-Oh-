"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, createJob, type Quality } from "@/lib/api";

const QUALITIES: { value: Quality; label: string }[] = [
  { value: "medium", label: "720p" },
  { value: "low", label: "480p preview (fast)" },
];

export function ProblemForm() {
  const router = useRouter();
  const [number, setNumber] = useState("");
  const [quality, setQuality] = useState<Quality>("medium");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const problem = Number(number);
    if (!Number.isInteger(problem) || problem < 1) {
      setError("Enter a LeetCode problem number, like 1 or 121.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const job = await createJob(problem, quality);
      // A finished render answers at once: go straight to the video.
      router.push(job.stage === "done" ? `/problems/${problem}` : `/jobs/${job.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Couldn't reach the server. Is the API running?",
      );
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3" noValidate>
      <div className="flex flex-wrap items-stretch gap-3">
        <label className="sr-only" htmlFor="problem">
          LeetCode problem number
        </label>
        <div className="flex items-center rounded-lg border border-outline bg-surface focus-within:border-active">
          <span className="pl-4 font-mono text-muted" aria-hidden>
            #
          </span>
          <input
            id="problem"
            inputMode="numeric"
            autoComplete="off"
            placeholder="121"
            value={number}
            onChange={(e) => setNumber(e.target.value.replace(/\D/g, "").slice(0, 5))}
            className="w-32 bg-transparent px-2 py-3 font-mono text-lg outline-none placeholder:text-outline"
            aria-describedby={error ? "problem-error" : undefined}
          />
        </div>
        <label className="sr-only" htmlFor="quality">
          Video quality
        </label>
        <select
          id="quality"
          value={quality}
          onChange={(e) => setQuality(e.target.value as Quality)}
          className="rounded-lg border border-outline bg-surface px-3 text-sm text-muted"
        >
          {QUALITIES.map((q) => (
            <option key={q.value} value={q.value}>
              {q.label}
            </option>
          ))}
        </select>
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-active px-6 py-3 font-semibold text-bg transition hover:brightness-110 disabled:opacity-60"
        >
          {busy ? "Starting…" : "Explain it"}
        </button>
      </div>
      {error && (
        <p id="problem-error" role="alert" className="text-sm text-bad">
          {error}
        </p>
      )}
    </form>
  );
}
