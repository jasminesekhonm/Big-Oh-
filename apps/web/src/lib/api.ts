// Typed access to the Big Oh! API. Types come from api-types.ts (pnpm gen:types),
// which is generated from FastAPI's OpenAPI schema: never edit that file by hand.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type Job = Schemas["JobOut"];
export type Stage = Schemas["Stage"];
export type Render = Schemas["RenderOut"];
export type Chapter = Schemas["Chapter"];
export type ProblemDetail = Schemas["ProblemDetail"];
export type GalleryItem = Schemas["GalleryItem"];
export type Approach = Schemas["ApproachOut"];
export type Quality = Schemas["JobOptions"]["quality"];

/** The browser talks to the API directly; server components may use an internal URL. */
export const PUBLIC_API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function serverApiUrl(): string {
  return process.env.API_URL ?? PUBLIC_API_URL;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function readError(res: Response): Promise<string> {
  try {
    const body: unknown = await res.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string") return detail;
      if (Array.isArray(detail)) return "That doesn't look like a problem number.";
    }
  } catch {
    // not JSON
  }
  return `The server answered ${res.status}.`;
}

// ── server side (Server Components) ──

/** null when the problem hasn't been rendered yet. */
export async function getProblem(id: number): Promise<ProblemDetail | null> {
  const res = await fetch(`${serverApiUrl()}/api/problems/${id}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new ApiError(res.status, await readError(res));
  return (await res.json()) as ProblemDetail;
}

export async function getGallery(): Promise<GalleryItem[]> {
  const res = await fetch(`${serverApiUrl()}/api/problems`, { cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, await readError(res));
  return (await res.json()) as GalleryItem[];
}

// ── browser side (Client Components) ──

export async function createJob(problem: number, quality: Quality): Promise<Job> {
  const res = await fetch(`${PUBLIC_API_URL}/api/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ problem, options: { quality } }),
  });
  if (!res.ok) throw new ApiError(res.status, await readError(res));
  return (await res.json()) as Job;
}

export async function getJob(id: string): Promise<Job | null> {
  const res = await fetch(`${PUBLIC_API_URL}/api/jobs/${id}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new ApiError(res.status, await readError(res));
  return (await res.json()) as Job;
}

export function jobEventsUrl(id: string): string {
  return `${PUBLIC_API_URL}/api/jobs/${id}/events`;
}

export function leetcodeUrl(slug: string): string {
  return `https://leetcode.com/problems/${slug}/`;
}

export function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
