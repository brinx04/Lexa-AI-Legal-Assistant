"""Deployment files must match what the code expects.

Each test here stands for a bug that only showed up when deploying: a setting
Compose never passed on, a probe for a page that doesn't exist, a volume Kafka
never wrote to.
"""
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
needs_repo = pytest.mark.skipif(not COMPOSE.exists(), reason="deployment files are not in the backend image")

# Settings an operator changes in .env and expects the containers to receive.
PASSED_THROUGH = (
    "ENVIRONMENT", "ALLOWED_ORIGINS", "LLM_MODEL_PRIMARY", "LLM_MODEL_FALLBACK",
    "QDRANT_COLLECTION", "MAX_UPLOAD_MB", "DAILY_DOCUMENTS_PER_USER", "DAILY_DOCUMENTS_SITE",
    "DAILY_QUESTIONS_PER_USER", "DAILY_QUESTIONS_SITE", "SAMPLES_ONLY", "KAFKA_ENABLED", "OTEL_ENABLED",
)


def _services() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def _settings(**overrides) -> Settings:
    base = {"POSTGRES_PASSWORD": "x", "REDIS_PASSWORD": "x", "GEMINI_API_KEY": "x"}
    return Settings(_env_file=None, **{**base, **overrides})


@pytest.mark.parametrize("key", ["", "k", "change-me", "default_unsafe_key", "generate-a-long-random-string", "a" * 31])
def test_production_refuses_a_weak_shared_key(key):
    with pytest.raises(ValidationError, match="LEXA_SECRET_API_KEY"):
        _settings(ENVIRONMENT="production", LEXA_SECRET_API_KEY=key)


def test_a_generated_key_is_accepted_in_production():
    assert _settings(ENVIRONMENT="production", LEXA_SECRET_API_KEY="n0T" * 11).is_production


def test_development_still_allows_a_short_key():
    assert not _settings(ENVIRONMENT="development", LEXA_SECRET_API_KEY="k").is_production


@needs_repo
@pytest.mark.parametrize("service", ["api", "worker"])
@pytest.mark.parametrize("name", PASSED_THROUGH)
def test_compose_passes_the_setting_with_the_same_default(service, name):
    value = _services()[service]["environment"][name]
    assert value == f"${{{name}:-{_default(name)}}}"


def _default(name: str) -> str:
    default = Settings.model_fields[name].default
    if default is None:
        return ""
    return str(default).lower() if isinstance(default, bool) else str(default)


@needs_repo
def test_kafka_writes_to_its_volume():
    kafka = _services()["kafka"]
    mounted = [v.split(":")[1] for v in kafka["volumes"]]
    assert kafka["environment"].get("KAFKA_LOG_DIRS") in mounted

    docs = yaml.safe_load_all((ROOT / "k8s/13-kafka.yaml").read_text(encoding="utf-8"))
    container = next(d for d in docs if d["kind"] == "StatefulSet")["spec"]["template"]["spec"]["containers"][0]
    env = {e["name"]: e["value"] for e in container["env"]}
    # A subfolder: a fresh cloud disk has a lost+found folder at its root, which Kafka refuses.
    assert env.get("KAFKA_LOG_DIRS", "").startswith(container["volumeMounts"][0]["mountPath"] + "/")


@needs_repo
def test_frontend_probe_points_at_a_real_page():
    docs = yaml.safe_load_all((ROOT / "k8s/23-frontend.yaml").read_text(encoding="utf-8"))
    container = next(d for d in docs if d["kind"] == "Deployment")["spec"]["template"]["spec"]["containers"][0]
    path = container["readinessProbe"]["httpGet"]["path"].strip("/")
    assert (ROOT / "frontend/src/app" / path / "page.tsx").exists()


@needs_repo
def test_kubernetes_runs_in_production_mode():
    config = yaml.safe_load((ROOT / "k8s/01-config.yaml").read_text(encoding="utf-8"))["data"]
    assert config.get("ENVIRONMENT") == "production"


@needs_repo
def test_go_dependencies_are_locked():
    assert (ROOT / "notifier/go.sum").exists()
    assert "notifier/go.sum" not in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
