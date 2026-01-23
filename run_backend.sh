#!/bin/bash
# Run PoliSpace FastAPI Backend

echo "Starting PoliSpace FastAPI Backend..."
echo "API Documentation will be available at: http://localhost:8000/api/docs"
echo "Health Check: http://localhost:8000/api/health"
echo ""

cd "$(dirname "$0")"
uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 --reload
