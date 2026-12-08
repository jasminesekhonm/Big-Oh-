"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getJob, jobEventsUrl, type Job, type Stage } from "@/lib/api";

const STEPS: { stage: Stage; label: string; detail: string }[] = [
  { stage: "fetching", label: "Fetching the problem", detail: "Title, examples and signature" },
  { stage: "planning", label: "Planning the lesson", detail: "Approaches, intuition, an example" },
  { stage: "verifying", label: "Testing every approach", detail: "Examples, random inputs, cross-checks" },
  { stage: "tracing", label: "Recording the code running", detail: "Every variable, step by step" },
  { stage: "rendering", label: "Animating", detail: "The longest step: a minute or three" },
  { stage: "publishing", label: "Publishing", detail: "Uploading the video" },
];
const ORDER: Stage[] = ["queued", ...STEPS.map((s) => s.stage), "done"];

function position(stage: Stage): number {
  // composing and narrating happen inside rendering for now
  if (stage === "composing" || stage === "narrating") return ORDER.indexOf("rendering");
  return ORDER.indexOf(stage);
}

export function JobProgress({ id }: { id: string }) {
  const router = useRouter();
  const [job, setJob] = useState<Job | null | undefined>(undefined);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    let closed = false;
    void getJob(id)
      .then((j) => !closed && setJob(j))
      .catch(() => {});
    const events = new EventSource(jobEventsUrl(id));
    events.addEventListener("job", (e) => {
      const next = JSON.parse((e as MessageEvent<string>).data) as Job;
      setJob(next);
      if (next.stage === "done" || next.stage === "failed") events.close();
    });
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      closed = true;
      events.close();
      clearInterval(tick);
    };
  }, [id]);

  useEffect(() => {
    if (job?.stage === "done") router.replace(`/problems/${job.problem_id}`);
  }, [job, router]);

  if (job === undefined) return <p className="text-muted">Loading…</p>;
  if (job === null) {
    return (
      <p className="text-muted">
        No such job. <Link href="/" className="text-active underline">Start a new one</Link>.
      </p>
    );
  }

  const failed = job.stage === "failed";
  const at = position(failed ? (job.failed_stage ?? "queued") : job.stage);
  const elapsed = Math.max(0, (now - new Date(job.created_at).getTime()) / 1000);

  return (
    <div className="flex max-w-xl flex-col gap-8">
      <div className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">
          Problem <span className="font-mono">#{job.problem_id}</span>
        </h1>
        <p className="text-muted" aria-live="polite">
          {failed
            ? "This one didn't make it."
            : job.stage === "done"
              ? "Done. Opening the video…"
              : job.stage === "queued"
                ? "Waiting for a free worker…"
                : `Working on it · ${Math.floor(elapsed / 60)}:${String(Math.floor(elapsed % 60)).padStart(2, "0")}`}
        </p>
      </div>

      <ol className="flex flex-col gap-1">
        {STEPS.map((step) => {
          const i = ORDER.indexOf(step.stage);
          const state = i < at ? "done" : i === at ? (failed ? "failed" : "active") : "todo";
          return (
            <li key={step.stage} className="flex items-start gap-4 rounded-lg px-3 py-2.5">
              <StepIcon state={state} />
              <div className="flex flex-col">
                <span className={state === "todo" ? "text-muted" : "text-ink"}>{step.label}</span>
                {state === "active" && <span className="text-sm text-muted">{step.detail}</span>}
              </div>
            </li>
          );
        })}
      </ol>

      {failed && (
        <div role="alert" className="flex flex-col gap-3 rounded-xl border border-bad/50 bg-bad/10 p-5">
          <p className="text-ink">{job.error ?? "Something went wrong."}</p>
          <Link href="/" className="self-start text-sm text-active underline">
            Try another problem
          </Link>
        </div>
      )}
    </div>
  );
}

function StepIcon({ state }: { state: "done" | "active" | "failed" | "todo" }) {
  const base = "mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border text-xs";
  if (state === "done")
    return <span className={`${base} border-good bg-good/15 text-good`} aria-label="done">✓</span>;
  if (state === "failed")
    return <span className={`${base} border-bad bg-bad/15 text-bad`} aria-label="failed">✕</span>;
  if (state === "active")
    return (
      <span className={`${base} border-active`} aria-label="in progress">
        <span className="size-2 animate-ping rounded-full bg-active" />
      </span>
    );
  return <span className={`${base} border-outline`} aria-label="to do" />;
}
