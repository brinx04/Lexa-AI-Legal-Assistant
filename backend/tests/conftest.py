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
os.environ["REDIS_PORT"] = "1"  # nothing listens here: rate limits must not touch a real Redis
os.environ.setdefault("LEXA_SECRET_API_KEY", "test-secret")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("KAFKA_ENABLED", "false")
os.environ.setdefault("OTEL_ENABLED", "false")
os.environ["KANOON_API_TOKEN"] = ""  # never call external services from tests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
