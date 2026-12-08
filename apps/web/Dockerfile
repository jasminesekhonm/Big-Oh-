# Big Oh! web front end: docker build -t bigoh-web apps/web
# NEXT_PUBLIC_API_URL is where browsers reach the API (inlined at build time);
# API_URL (runtime) is where the server reaches it, e.g. http://api:8000 in compose.
ARG NODE_IMAGE=node:22-alpine

FROM ${NODE_IMAGE} AS build
RUN npm install -g pnpm@12.26.0
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM ${NODE_IMAGE} AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=1000:1000 /app/.next/standalone ./
COPY --from=build --chown=1000:1000 /app/.next/static ./.next/static
USER 1000:1000
EXPOSE 3000
CMD ["node", "server.js"]
