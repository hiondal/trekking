FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# 의존성 먼저 설치(캐시 활용): uv.lock 고정 판 그대로
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# 소스 복사(app/, run_*.py, rag-source/)
COPY . .

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 8000

# create_app 팩토리를 uvicorn으로 실행(run_api.py와 같은 진입점)
CMD ["uvicorn", "app.presentation.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
