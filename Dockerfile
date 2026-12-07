FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EVIDENT_BACKEND=fixture \
    EVIDENT_API_HOST=0.0.0.0 \
    EVIDENT_DASHBOARD_HOST=0.0.0.0 \
    EVIDENT_DB_PATH=/var/lib/evident/evidence.duckdb

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY data/synthetic ./data/synthetic
RUN pip install --no-cache-dir .

EXPOSE 8000 8501
CMD ["evident-api"]
