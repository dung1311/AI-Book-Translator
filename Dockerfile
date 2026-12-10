# Application image shared by the API, the migration job and the Temporal workers.

FROM node:22.22-bookworm-slim AS web
RUN npm install --global pnpm@12.28.0
WORKDIR /web
COPY apps/web/package.json apps/web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web/ ./
RUN pnpm build

FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    ABT_HOST=0.0.0.0 \
    ABT_WEB_DIST=/app/web
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ca-certificates \
        fontconfig \
        fonts-dejavu-core \
        fonts-dejavu-extra \
        fonts-noto-core \
        libglib2.0-0t64 \
        libharfbuzz-subset0 \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f
COPY --from=uv /uv /usr/local/bin/uv
RUN uv python install 3.12
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages/ packages/
COPY apps/api/ apps/api/
COPY workers/ workers/
COPY services/ services/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-packages --no-dev --no-editable \
    && rm -rf packages apps workers services
COPY --from=web /web/dist /app/web
RUN useradd --create-home --uid 10001 abt && mkdir -p /work && chown abt /work
USER abt
