FROM python:3.12-slim

# Security: run as non-root
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

WORKDIR /app

# Install dependencies first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY approval_service/ ./approval_service/
COPY migrations/ ./migrations/
COPY alembic.ini .

# Drop to non-root
USER appuser

EXPOSE 8000

# Run migrations then start the server
CMD ["sh", "-c", "alembic upgrade head && uvicorn approval_service.main:app --host 0.0.0.0 --port 8000"]
