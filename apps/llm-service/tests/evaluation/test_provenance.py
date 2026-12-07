from __future__ import annotations

import pytest
from app.core.config import Settings

from evaluation.provenance import (
    ProvenanceError,
    build_runtime_identity,
    canonical_sha256,
    evaluation_fingerprint,
    generation_fingerprint,
    validate_runtime_identity,
)


@pytest.mark.parametrize("service", [None, object()])
def test_actual_service_without_profile_is_rejected(service: object) -> None:
    with pytest.raises(ProvenanceError, match="profile is unavailable"):
        build_runtime_identity(Settings(_env_file=None), service=service)


def test_canonical_fingerprint_ignores_object_key_order() -> None:
    assert canonical_sha256({"b": 2, "a": 1}) == canonical_sha256({"a": 1, "b": 2})


def test_evaluation_fingerprint_changes_with_saved_prediction_or_rubric() -> None:
    base = {
        "selected_responses": {"case-001": "response-a"},
        "scorer_version": "llm04-temporal-v1",
        "expectation_sha256": "expectations-a",
        "rubric_identity": "rubric-a",
        "review_sha256": None,
    }
    fingerprint = evaluation_fingerprint(**base)
    assert fingerprint != evaluation_fingerprint(**{**base, "selected_responses": {"case-001": "response-b"}})
    assert fingerprint != evaluation_fingerprint(**{**base, "rubric_identity": "rubric-b"})
    assert fingerprint != evaluation_fingerprint(**{**base, "selected_responses": {"case-001": "response-a", "case-002": None}})
    assert fingerprint != evaluation_fingerprint(**{**base, "selected_responses": {"case-001": None}})
    assert evaluation_fingerprint(**{**base, "selected_responses": {"case-001": "response-a", "case-002": None}}) == evaluation_fingerprint(**{**base, "selected_responses": {"case-002": None, "case-001": "response-a"}})


def test_generation_fingerprint_binds_profile_and_implementation_revision() -> None:
    base = {
        "dataset_id": "dataset-a",
        "dataset_version": "1.0.0",
        "case_id": "case-001",
        "split": "development",
        "runtime_identity": {"git_sha": "a" * 40, "profile": {"extraction": "extract-v1.1"}},
    }
    fingerprint = generation_fingerprint(base)
    assert fingerprint != generation_fingerprint({**base, "runtime_identity": {"git_sha": "b" * 40, "profile": {"extraction": "extract-v1.1"}}})
    assert fingerprint != generation_fingerprint({**base, "runtime_identity": {"git_sha": "a" * 40, "profile": {"extraction": "extract-v1.0"}}})


def test_runtime_identity_mismatch_is_rejected() -> None:
    expected = {
        "schema_version": "llm-04.5a-runtime-v1",
        "git_sha": "a" * 40,
        "worktree_clean": True,
        "source_sha256": "b" * 64,
        "profile": {"temporal_policy": "v2"},
        "runtime_configuration": {},
    }
    validate_runtime_identity(expected, expected)
    with pytest.raises(ProvenanceError, match="runtime identity"):
        validate_runtime_identity({**expected, "git_sha": "c" * 40}, expected)


@pytest.mark.parametrize("actual", [None, {}, {"git_sha": "a" * 40}])
def test_missing_runtime_provenance_is_rejected(actual: object) -> None:
    expected = {
        "schema_version": "llm-04.5a-runtime-v1",
        "git_sha": "a" * 40,
        "worktree_clean": True,
        "source_sha256": "b" * 64,
        "profile": {"temporal_policy": "v2"},
        "runtime_configuration": {},
    }
    with pytest.raises(ProvenanceError, match="runtime identity"):
        validate_runtime_identity(actual, expected)
