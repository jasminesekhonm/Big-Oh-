# Big Oh! web

Next.js (App Router, TypeScript strict, Tailwind 4) front end for the Big Oh! API.

```bash
pnpm install          # or: npx pnpm@12.26.0 install
pnpm dev              # http://localhost:3000, expects the API on :8000 (NEXT_PUBLIC_API_URL)
pnpm gen:types        # regenerate src/lib/api-types.ts from the backend's OpenAPI schema
pnpm lint && pnpm typecheck && pnpm build
```

Pages: `/` (problem form and gallery), `/jobs/[id]` (live progress over SSE),
`/problems/[id]` (video with chapters, approaches, complexity and code).
