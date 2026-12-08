import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Approaches } from "@/components/Approaches";
import { Difficulty } from "@/components/Difficulty";
import { Player } from "@/components/Player";
import { getProblem, leetcodeUrl } from "@/lib/api";

export const metadata: Metadata = { title: "Explainer" };

export default function ProblemPage({ params }: PageProps<"/problems/[id]">) {
  return (
    <Suspense fallback={<ProblemSkeleton />}>
      {params.then(({ id }) => (
        <ProblemView id={id} />
      ))}
    </Suspense>
  );
}

async function ProblemView({ id }: { id: string }) {
  const number = Number(id);
  if (!Number.isInteger(number) || number < 1) notFound();
  const detail = await getProblem(number);
  if (detail === null) {
    return (
      <div className="flex max-w-xl flex-col gap-4">
        <h1 className="text-3xl font-semibold">
          Problem <span className="font-mono">#{number}</span>
        </h1>
        <p className="text-muted">There&apos;s no video for this problem yet.</p>
        <Link href="/" className="self-start text-active underline">
          Make one from the home page
        </Link>
      </div>
    );
  }

  const { problem, lesson, render } = detail;
  return (
    <article className="grid gap-10 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="flex flex-col gap-6">
        <header className="flex flex-col gap-2">
          <div className="flex items-baseline gap-3">
            <span className="font-mono text-muted">#{problem.id}</span>
            <Difficulty level={problem.difficulty} />
            {lesson.degraded && (
              <span className="text-xs text-muted" title="An approach failed verification and was left out">
                · partial
              </span>
            )}
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">{problem.title}</h1>
        </header>
        <Player src={render.video_url} chapters={render.chapters} title={problem.title} />
      </div>

      <aside className="flex flex-col gap-8">
        <section className="flex flex-col gap-3">
          <h2 className="text-sm uppercase tracking-wide text-muted">The problem</h2>
          <p>{lesson.summary}</p>
          <a
            href={leetcodeUrl(problem.slug)}
            target="_blank"
            rel="noreferrer"
            className="self-start text-sm text-data underline underline-offset-4"
          >
            Read the full statement on LeetCode ↗
          </a>
          {problem.tags.length > 0 && (
            <ul className="flex flex-wrap gap-1.5">
              {problem.tags.map((t) => (
                <li key={t} className="rounded-md border border-outline/60 px-2 py-0.5 text-xs text-muted">
                  {t}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="flex flex-col gap-3">
          <h2 className="text-sm uppercase tracking-wide text-muted">Approaches</h2>
          <Approaches approaches={lesson.approaches} />
        </section>

        <section className="flex flex-col gap-2 rounded-xl border border-accent/50 bg-accent/10 p-4">
          <h2 className="text-sm uppercase tracking-wide text-accent">Takeaway</h2>
          <p>{lesson.takeaway}</p>
        </section>
      </aside>
    </article>
  );
}

function ProblemSkeleton() {
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]" aria-hidden>
      <div className="flex flex-col gap-6">
        <div className="h-16 w-2/3 animate-pulse rounded-lg bg-surface" />
        <div className="aspect-video w-full animate-pulse rounded-xl bg-surface" />
      </div>
      <div className="h-96 animate-pulse rounded-xl bg-surface" />
    </div>
  );
}
