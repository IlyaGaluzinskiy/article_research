#!/bin/sh
set -e

# Run Alembic migrations
echo "Running database migrations..."
alembic upgrade head

# Start the application (CMD from docker-compose overrides this default)
exec "$@"
