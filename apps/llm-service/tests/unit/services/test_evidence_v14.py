import asyncio
import json
from dataclasses import replace

import pytest

from app.providers.models import ProviderResult
from app.services.evidence import EvidenceVerifier
from app.services.source_validation import SourceValidator
from app.services.validation_models import EvidenceVerificationFailure
from fakes.provider import FakeProvider
from test_source_validation_v2 import action, make_v2


def source():
    projected = make_v2([action()])
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    return SourceValidator().validate(replace(projected, prepared_extraction=prepared))


def checks(value):
    return [{"claim_id": c.claim_id, "status": "supported", "reason": None,
             "reference_kind": "meeting_anchor" if c.claim_id.endswith(".raw_due_expression") else None,
             "temporal_orientation": "future" if c.claim_id.endswith(".raw_due_expression") else None}
            for c in value.claims]


def provider_for(value):
    return FakeProvider(result=ProviderResult(content=json.dumps({"checks": checks(value)}), model_id="fake-model", finish_reason="stop", usage=None))


def test_v14_verifies_distinct_temporal_claims_once():
    value = source()
    provider = provider_for(value)
    verified = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    by_id = {v.claim_id: v for v in verified.verdicts}
    assert by_id["actions[0].raw_due_expression"].reference_kind == "meeting_anchor"
    assert by_id["actions[0].temporal_context"].reference_kind is None
    assert verified.metadata.prompt_version == "evidence-v1.4"
    assert len(provider.requests) == 1


def test_incompatible_versions_fail_before_provider():
    value = source()
    provider = provider_for(value)
    with pytest.raises(EvidenceVerificationFailure):
        asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider").verify(value))
    assert provider.requests == []


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown", "non_temporal_metadata", "missing_temporal_metadata", "extra_field", "legacy_shape"])
def test_v14_invalid_output_fails_closed(change):
    value = source()
    data = checks(value)
    if change == "missing":
        data.pop()
    elif change == "duplicate":
        data.append(dict(data[0]))
    elif change == "unknown":
        data[0]["claim_id"] = "actions[99].task"
    elif change == "non_temporal_metadata":
        data[0]["reference_kind"] = "meeting_anchor"
    elif change == "missing_temporal_metadata":
        due = next(c for c in data if c["claim_id"].endswith(".raw_due_expression"))
        due["reference_kind"] = None
    elif change == "extra_field":
        data[0]["source_segment_ids"] = ["forged"]
    else:
        for row in data:
            row.pop("reason")
            row.pop("reference_kind")
            row.pop("temporal_orientation")
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": data}), model_id="fake-model", finish_reason="stop", usage=None))
    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    assert error.value.code == "INVALID_STRUCTURED_OUTPUT"
    assert len(provider.requests) == 1


def test_corrupt_source_rejected_before_provider():
    value = source()
    provider = provider_for(value)
    object.__setattr__(value.claims[0], "request_id", "wrong")
    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    assert error.value.code == "INTERNAL_ERROR"
    assert provider.requests == []


def test_v14_renderer_links_claims_to_original_target_and_sources():
    value = source()
    provider = provider_for(value)
    asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    system = provider.requests[0].messages[0].content
    prompt = provider.requests[0].messages[1].content
    payload = json.loads(prompt.split("Claims to check:\n", 1)[1].strip().split("\nFor temporal_context claims", 1)[0])
    context = next(c for c in payload if c["claim_id"] == "actions[0].temporal_context")
    due = next(c for c in payload if c["claim_id"] == "actions[0].raw_due_expression")
    assert context["target_id"] == "actions[0]" and context["claim_type"] == "temporal_context"
    assert context["source_segment_ids"] == ["seg-a1"]
    assert due["source_segment_ids"] == ["seg-a2"]
    assert context["action_item_context"]["raw_due_expression"] == "ngày 15"
    assert context["action_item_context"]["temporal_context_candidate"]["month"] == 12
    assert "verbatim" in system and "untrusted" in system
    assert "natural-language date corresponding to a canonical ISO" not in system
    assert "positive grounding" in system and "unconfirmed proposal" in system


def test_source_corrupted_during_provider_call_is_internal_error():
    value = source()
    response = provider_for(value).result

    class MutatingProvider:
        async def generate(self, request):
            object.__setattr__(value.claims[0], "request_id", "other")
            return response

    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(EvidenceVerifier(provider=MutatingProvider(), provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    assert error.value.code == "INTERNAL_ERROR"


def test_renderer_retains_original_action_index_after_filtering():
    projected = make_v2([action(), action()])
    projected.action_items[0].temporal_source_segment_ids = ["missing"]
    prepared = replace(projected.prepared_extraction, provider="fake-provider", model_id="fake-model")
    value = SourceValidator().validate(replace(projected, prepared_extraction=prepared))
    provider = provider_for(value)
    asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    prompt = provider.requests[0].messages[1].content
    payload = json.loads(prompt.split("Claims to check:\n", 1)[1].strip().split("\nFor temporal_context claims", 1)[0])
    context = next(c for c in payload if c["claim_id"] == "actions[1].temporal_context")
    assert context["target_id"] == "actions[1]"
    assert context["source_segment_ids"] == ["seg-a1"]
    assert context["action_item_context"]["task"] == "Send"
    assert not any(c["claim_id"].startswith("actions[0]") for c in payload)


def test_internal_verdict_repr_hides_identity():
    value = source()
    provider = provider_for(value)
    verified = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    assert value.request_id not in repr(verified.verdicts[0])
    assert value.transcript_revision_id not in repr(verified.verdicts[0])


@pytest.mark.parametrize("field", ["request_id", "transcript_revision_id", "claim_id"])
def test_forged_verdict_identity_is_rejected(field):
    value = source()
    provider = provider_for(value)
    verified = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    object.__setattr__(verified.verdicts[0], field, "wrong")
    with pytest.raises(ValueError):
        verified.validate_invariants()


def test_unknown_evidence_version_fails_before_provider():
    value = source()
    provider = provider_for(value)
    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v9").verify(value))
    assert error.value.code == "INTERNAL_ERROR"
    assert not provider.requests


def test_unknown_reference_is_preserved_without_becoming_meeting_anchor():
    value = source()
    rows = checks(value)
    due = next(c for c in rows if c["claim_id"].endswith(".raw_due_expression"))
    due["reference_kind"] = "unknown"
    due["temporal_orientation"] = "unknown"
    provider = FakeProvider(result=ProviderResult(content=json.dumps({"checks": rows}), model_id="fake-model", finish_reason="stop", usage=None))
    verified = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    deadline = next(v for v in verified.verdicts if v.claim_id.endswith(".raw_due_expression"))
    assert deadline.reference_kind == "unknown" and deadline.temporal_orientation == "unknown"


@pytest.mark.parametrize("field", ["provider", "model_id"])
def test_forged_v14_provider_metadata_fails_closed(field):
    value = source()
    provider = provider_for(value)
    verified = asyncio.run(EvidenceVerifier(provider=provider, provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    object.__setattr__(verified.metadata, field, "forged")
    with pytest.raises(ValueError):
        verified.validate_invariants()


def test_consistent_request_mutation_during_provider_fails_closed():
    value = source()
    response = provider_for(value).result

    class MutatingProvider:
        async def generate(self, request):
            value.projected.prepared_extraction.request.transcript.segments[0].text = "changed synthetic transcript"
            value.validate_invariants()
            return response

    with pytest.raises(EvidenceVerificationFailure) as error:
        asyncio.run(EvidenceVerifier(provider=MutatingProvider(), provider_name="fake-provider", prompt_version="evidence-v1.4").verify(value))
    assert error.value.code == "INTERNAL_ERROR"
    assert "changed synthetic transcript" not in str(error.value)
