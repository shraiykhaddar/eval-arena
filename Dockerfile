# Sandbox for running submitted code during pytest checks.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /arena

COPY pyproject.toml README.md ./
COPY src ./src
RUN uv sync --no-dev

COPY tasks ./tasks

# Submitted code runs as an unprivileged user with no network credentials.
RUN useradd --create-home --shell /usr/sbin/nologin runner \
    && chown -R runner:runner /arena
USER runner

ENTRYPOINT ["uv", "run", "eval-arena"]
CMD ["tasks"]
