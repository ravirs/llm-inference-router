FROM python:3.13-slim
RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src src
COPY config config
RUN uv sync --frozen --no-dev --no-editable
RUN useradd --no-create-home router
USER router
EXPOSE 8080
CMD ["/app/.venv/bin/llm-router", "serve", "--host", "0.0.0.0"]
