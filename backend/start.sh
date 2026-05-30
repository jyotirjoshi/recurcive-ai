#!/bin/bash
# Render start script — runs DB migrations then starts the server

set -e

echo "=== ReconcileAI Backend Startup ==="

# Create tables and seed demo data
echo "Running database setup..."
python -c "
from app.db.base import engine, Base
Base.metadata.create_all(bind=engine)
print('Tables created')
from app.db.seed import seed_database
seed_database()
print('Seed complete')
"

# Start the API server
echo "Starting API server..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 2
