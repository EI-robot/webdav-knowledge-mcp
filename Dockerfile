ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE} AS build

WORKDIR /build
COPY pyproject.toml README.pypi.md LICENSE NOTICE ./
COPY src/ ./src/
RUN python -m pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

FROM ${PYTHON_IMAGE}

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    NUTSTORE_ENV_FILE=/run/secrets/nutstore.env \
    NUTSTORE_INDEX_DIR=/var/lib/webdav-knowledge-mcp/index \
    NUTSTORE_EMBEDDING_CACHE=/var/lib/webdav-knowledge-mcp/embedding

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /wheels/ /wheels/
RUN set -- /wheels/*.whl; \
    python -m pip install --no-cache-dir "$1[semantic]" && rm -r /wheels

RUN groupadd --gid 10001 nutstore \
    && useradd --uid 10001 --gid nutstore --create-home nutstore \
    && install -d -o nutstore -g nutstore /var/lib/webdav-knowledge-mcp/index /var/lib/webdav-knowledge-mcp/embedding \
    && chown nutstore:nutstore /var/lib/webdav-knowledge-mcp \
    && install -d /run/secrets

WORKDIR /home/nutstore
USER nutstore
ENTRYPOINT ["webdav-knowledge-mcp"]
