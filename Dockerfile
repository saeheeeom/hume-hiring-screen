FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
COPY --chown=user pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY --chown=user . .
EXPOSE 7860
CMD [".venv/bin/uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "7860"]
