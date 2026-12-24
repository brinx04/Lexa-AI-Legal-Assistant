"""
Test configuration. Unit tests need no external services: Postgres is
replaced by in-memory SQLite, Celery/Kafka/Qdrant are never contacted.
"""
import os
import sys
from pathlib import Path

# Settings are read at import time — provide dummies before importing the app.
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("REDIS_PASSWORD", "test")
os.environ.setdefault("GEMINI_API_KEY", "test")
# Nothing listens here. Tests must never reach the services of whoever runs them.
os.environ["REDIS_PORT"] = os.environ["POSTGRES_PORT"] = "1"
os.environ["REDIS_HOST"] = os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["QDRANT_URL"] = "http://127.0.0.1:1"
os.environ.setdefault("LEXA_SECRET_API_KEY", "test-secret")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("KAFKA_ENABLED", "false")
os.environ.setdefault("OTEL_ENABLED", "false")
os.environ["KANOON_API_TOKEN"] = ""  # never call external services from tests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
