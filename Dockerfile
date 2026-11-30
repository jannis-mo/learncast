# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    LEARNCAST_CONFIG=/config/config.yaml
RUN groupadd --gid 10001 learncast && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin learncast
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels
# /data: sqlite + audio (rw) · /secrets: NotebookLM session (rw, cookies rotate) · /config: yaml (ro)
RUN mkdir -p /data /secrets /config && chown learncast:learncast /data /secrets
USER learncast
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4).status == 200 else 1)"
ENTRYPOINT ["learncast"]
CMD ["serve"]
