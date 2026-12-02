FROM node:22.14.0-bookworm-slim AS web-build
WORKDIR /app/web

COPY web/package.json web/package-lock.json ./
RUN npm ci

COPY cypher/ /app/cypher/
COPY web/index.html web/tsconfig.json web/vercel.json web/vite.config.ts ./
COPY web/public/ ./public/
COPY web/src/ ./src/
RUN npm run build

FROM python:3.13-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.17 /uv /usr/local/bin/uv
WORKDIR /app
ENV DO_NOT_TRACK=1 RELATE_TELEMETRY=off PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --no-managed-python

COPY src/ ./src/
COPY cypher/ ./cypher/
COPY families/ ./families/
COPY rules/ ./rules/
COPY sources/ ./sources/
COPY results/ ./results/
RUN uv sync --frozen --no-dev --no-managed-python

COPY --from=web-build /app/web/dist/ ./web/dist/
EXPOSE 8080
CMD ["sh", "-ec", "uv run --no-sync everyheir check-opinions && exec python -m http.server 8080 --bind 0.0.0.0 --directory web/dist"]
