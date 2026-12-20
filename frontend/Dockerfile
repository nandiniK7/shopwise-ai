# syntax=docker/dockerfile:1
# ShopWise AI — production web image (docs/deployment-guide.md).
#
#   docker build --build-arg BACKEND_URL=http://backend:8000 -t shopwise-web ./frontend
#
# BACKEND_URL is a BUILD argument: Next.js compiles the /api/v1 rewrite into the
# route manifest at build time. Point it at the API as seen from this container.

ARG NODE_IMAGE=node:24-slim

# ---------------------------------------------------------------- dependencies
FROM ${NODE_IMAGE} AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund

# ---------------------------------------------------------------- build
FROM ${NODE_IMAGE} AS build
WORKDIR /app
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=${BACKEND_URL} \
    NEXT_OUTPUT_STANDALONE=1 \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Git does not track empty directories; ensure COPY works even with no public assets.
RUN mkdir -p public && npm run build

# ---------------------------------------------------------------- runtime
FROM ${NODE_IMAGE} AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
# Standalone output: a minimal server.js plus only the node_modules it imports
# (no dev dependencies, no source). Owned by root, run as the unprivileged "node" user.
COPY --from=build /app/public ./public
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static

USER node
EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/login').then(r => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"]

# Exec form: node is PID 1 and receives SIGTERM directly.
CMD ["node", "server.js"]
