import { Suspense } from "react";
import { Gallery, GallerySkeleton } from "@/components/Gallery";
import { ProblemForm } from "@/components/ProblemForm";

export default function Home() {
  return (
    <div className="flex flex-col gap-16">
      <section className="flex max-w-2xl flex-col gap-6 pt-6">
        <h1 className="text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
          From brute force to the <span className="text-active">“oh!”</span>
        </h1>
        <p className="text-lg text-muted">
          Enter a LeetCode problem number. You get an animated walkthrough: the slow
          solution, the wasted work it does, the trick that removes it, and the code, all
          drawn from the solutions actually running.
        </p>
        <ProblemForm />
      </section>

      <section id="gallery" className="flex scroll-mt-8 flex-col gap-5">
        <h2 className="text-xl font-semibold">Gallery</h2>
        <Suspense fallback={<GallerySkeleton />}>
          <Gallery />
        </Suspense>
      </section>
    </div>
  );
}
