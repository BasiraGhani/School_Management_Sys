# syntax=docker/dockerfile:1
# Production image of the web front: the built app served by Caddy, which also terminates
# HTTPS and forwards /api to the backend (P9-04, docs/DEPLOYMENT.md).

FROM node:26.14.0-trixie-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .
# Type-checks, bundles, and fails if the build would load anything from the internet.
RUN npm run build

FROM caddy:2.11.9-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
