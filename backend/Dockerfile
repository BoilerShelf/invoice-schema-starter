FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# EXTRAS adds optional packages. Docling, the local PDF reader, is included by default.
ARG EXTRAS="--extra docling"
# The packages are large: the default 30 seconds is too short on a slow connection.
ENV UV_HTTP_TIMEOUT=300
RUN uv sync --frozen --no-dev $EXTRAS
# Docling's models are fetched now, so that the first PDF needs no download.
RUN if [ -x .venv/bin/docling-tools ]; then \
    .venv/bin/docling-tools models download layout tableformer rapidocr -o /opt/docling-models; fi
ENV DOCLING_ARTIFACTS_PATH=/opt/docling-models
COPY . .
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
