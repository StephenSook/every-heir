FROM node:22.14.0-bookworm-slim AS web-build
WORKDIR /app/web

COPY web/package.json web/package-lock.json ./
RUN npm ci

COPY cypher/ /app/cypher/
COPY data/export/ /app/data/export/
COPY data/MANIFEST.sha256 data/every-heir.rl /app/data/
COPY docs/refusals.json docs/engine.md /app/docs/
COPY docs/states/sources/ /app/docs/states/sources/
COPY rules/ /app/rules/
COPY src/everyheir/quotes.py src/everyheir/rules.py /app/src/everyheir/
COPY src/everyheir/states/rules.py /app/src/everyheir/states/
COPY src/everyheir/states/cypher/ /app/src/everyheir/states/cypher/
COPY sources/manifest.json /app/sources/
COPY sources/pages.json /app/sources/
COPY vectors/states.json /app/vectors/
COPY vercel.json /app/
COPY README.md /app/
COPY web/index.html web/tsconfig.json web/vite.config.ts ./
COPY web/plugins/ ./plugins/
COPY web/scripts/ ./scripts/
COPY web/public/ ./public/
COPY web/src/ ./src/
ARG EVERY_HEIR_BUILD_SHA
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
COPY ontology/ ./ontology/
COPY rules/ ./rules/
COPY sources/ ./sources/
COPY results/ ./results/
RUN uv sync --frozen --no-dev --no-managed-python

COPY --from=web-build /app/web/dist/ ./web/dist/
# The preview sends the headers vercel.json sets, so it has the hosted page's protections.
COPY vercel.json ./
COPY scripts/serve_preview.py ./scripts/
EXPOSE 8080
CMD ["sh", "-ec", "uv run --no-sync everyheir check-opinions && exec python scripts/serve_preview.py --directory web/dist --bind 0.0.0.0 --port 8080"]
