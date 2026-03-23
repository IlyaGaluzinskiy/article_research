#!/bin/sh
set -e
# Workers share the same image as the backend but must NOT run migrations.
# Migrations are solely the backend's responsibility.
exec "$@"
