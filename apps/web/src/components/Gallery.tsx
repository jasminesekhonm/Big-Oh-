import Link from "next/link";
import { formatTime, getGallery } from "@/lib/api";
import { Difficulty } from "./Difficulty";

export async function Gallery() {
  let items;
  try {
    items = await getGallery();
  } catch {
    return <p className="text-sm text-muted">The gallery is unavailable right now.</p>;
  }
  if (items.length === 0) {
    return (
      <p className="text-sm text-muted">Nothing rendered yet. Enter a problem number above.</p>
    );
  }
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {items.map(({ problem, summary, render }) => (
        <li key={problem.id}>
          <Link
            href={`/problems/${problem.id}`}
            className="flex h-full flex-col gap-3 rounded-xl border border-outline/70 bg-surface p-5 transition hover:border-active/70"
          >
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-mono text-sm text-muted">#{problem.id}</span>
              <Difficulty level={problem.difficulty} />
            </div>
            <h3 className="text-lg font-semibold leading-snug">{problem.title}</h3>
            <p className="line-clamp-3 text-sm text-muted">{summary}</p>
            <span className="mt-auto font-mono text-xs text-muted">
              {formatTime(render.duration_s)} · {render.chapters.length} chapters
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function GallerySkeleton() {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-hidden>
      {[0, 1, 2].map((i) => (
        <li key={i} className="h-40 animate-pulse rounded-xl border border-outline/40 bg-surface" />
      ))}
    </ul>
  );
}
