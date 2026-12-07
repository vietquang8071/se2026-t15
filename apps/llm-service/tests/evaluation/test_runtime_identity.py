from __future__ import annotations

from fastapi import FastAPI
from asgi_client import ASGITestClient as TestClient

from app.core.config import Settings
from evaluation.provenance import RUNTIME_IDENTITY_PATH
from evaluation.runtime import create_evaluation_app


def test_runtime_identity_route_uses_created_temporal_pipeline_and_authentication(
    monkeypatch,
) -> None:
    monkeypatch.setenv("LLM_SERVICE_TOKEN", "runtime-identity-test-token")
    monkeypatch.setenv("OPENROUTER_API_KEY", "runtime-identity-test-key")
    settings = Settings(_env_file=None)
    identity = {
        "schema_version": "llm-04.5a-runtime-v1",
        "git_sha": "a" * 40,
        "worktree_clean": True,
        "source_sha256": "b" * 64,
        "profile": {
            "extraction": "extract-v1.1",
            "candidate": "candidate-v2",
            "evidence": "evidence-v1.4",
            "verdict": "v1.4",
            "temporal_policy": "v2",
        },
        "runtime_configuration": {"model_id": "model-under-test"},
    }
    monkeypatch.setattr("evaluation.runtime.build_runtime_identity", lambda *args, **kwargs: identity)

    app = create_evaluation_app(settings=settings)
    assert isinstance(app, FastAPI)
    with TestClient(app) as client:
        assert client.get(RUNTIME_IDENTITY_PATH).status_code == 401
        response = client.get(
            RUNTIME_IDENTITY_PATH,
            headers={"Authorization": "Bearer runtime-identity-test-token"},
        )
    assert response.status_code == 200
    assert response.json() == identity
