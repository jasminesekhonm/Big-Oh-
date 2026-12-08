import type { Metadata } from "next";
import { Suspense } from "react";
import { JobProgress } from "@/components/JobProgress";

export const metadata: Metadata = { title: "Making your video" };

// Not async: the params promise is awaited below the Suspense boundary, so the page
// shell prerenders and only the job id streams in.
export default function JobPage({ params }: PageProps<"/jobs/[id]">) {
  return (
    <Suspense fallback={<p className="text-muted">Loading…</p>}>
      {params.then(({ id }) => (
        <JobProgress id={id} />
      ))}
    </Suspense>
  );
}
