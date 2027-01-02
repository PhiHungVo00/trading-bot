# syntax=docker/dockerfile:1
FROM python:3.12-slim AS wheel
WORKDIR /build
COPY pyproject.toml README.md setup.py MANIFEST.in ./
COPY examples/maker_replay_synthetic.json examples/spot_triangle_synthetic.json ./examples/
COPY tradebot/ ./tradebot/
RUN python -m pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN --mount=type=bind,from=wheel,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --no-deps /wheels/*.whl \
    && groupadd --gid 10001 tradebot \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /state tradebot \
    && install -d -m 0750 -o 10001 -g 10001 /state
WORKDIR /state
USER 10001:10001
ENTRYPOINT ["tradebot"]
CMD ["demo"]
