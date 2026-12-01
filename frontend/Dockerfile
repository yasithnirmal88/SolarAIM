# Stage 1: build the single-page app with Node 24 (vitest and the toolchain need it).
FROM node:24-alpine AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .
# "/" makes the app call /api/... on the page's own origin (see frontend/src/api/client.ts).
# nginx proxies /api and /health to the backend. Override only if the API lives elsewhere.
ARG VITE_API_BASE_URL=/
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# Stage 2: nginx (non-root) serves dist/ and proxies the API.
FROM nginxinc/nginx-unprivileged:1.27-alpine

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

ENV BACKEND_UPSTREAM=backend:8000
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/nginx-health || exit 1
