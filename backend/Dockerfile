FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Install dependencies first (better layer caching)
COPY pyproject.toml ./
RUN uv pip install --system -e "." 2>&1

# Copy application code
COPY . .

# Backend entrypoint: runs migrations then starts the app
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Worker entrypoint: skips migrations (backend owns that)
COPY worker-entrypoint.sh /worker-entrypoint.sh
RUN chmod +x /worker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
