from app.core.config import Settings
from app.services.factory import create_verified_extraction_service
from app.services.response_builder import ResponseBuilder
from app.services.temporal_safeguards import TemporalReviewProcessor


def test_factory_activates_one_verified_temporal_profile():
    service = create_verified_extraction_service(Settings())
    assert service._orchestrator._preflight._prompt_version == "extract-v1.1"
    assert service._verifier._prompt_version == "evidence-v1.4"
    assert service._temporal_processor._temporal_policy == "v2"
    assert service._response_builder._temporal_processor is service._temporal_processor


def test_response_builder_uses_injected_processor():
    processor = TemporalReviewProcessor(temporal_policy="v2")
    assert ResponseBuilder(temporal_processor=processor)._temporal_processor is processor


def test_incompatible_profile_is_rejected():
    import pytest
    from app.services.pipeline_profile import PipelineProfile
    with pytest.raises(ValueError):
        PipelineProfile("extract-v1.1", "candidate-v1", "evidence-v1.4", "v1.4", "v2")


def test_factory_rejects_incompatible_preflight():
    import pytest
    from app.services.preflight import ExtractionPreflight
    with pytest.raises(ValueError):
        create_verified_extraction_service(Settings(), preflight=ExtractionPreflight())


def test_application_default_uses_temporal_profile():
    from app.main import create_app
    app = create_app(settings=Settings())
    assert app.state.extraction_service._profile.temporal_policy == "v2"


def test_constructor_shares_custom_processor_by_default():
    from app.services.evidence import EvidenceVerifier
    from app.services.pipeline_profile import TEMPORAL_PROFILE
    from app.services.verified_extraction import VerifiedExtractionService
    processor = TemporalReviewProcessor(temporal_policy="v2")
    verifier = EvidenceVerifier(provider=object(), provider_name="fake", prompt_version="evidence-v1.4")
    service = VerifiedExtractionService(orchestrator=object(), verifier=verifier, temporal_processor=processor, profile=TEMPORAL_PROFILE)
    assert service._response_builder._temporal_processor is processor


def test_v2_builder_rejects_different_resolver():
    import pytest
    from app.services.validation_models import ResponseConstructionFailure
    from test_temporal_safeguards_v2 import verified
    processor = TemporalReviewProcessor(temporal_policy="v2")
    validated = processor.process(verified("2026-12-15"))
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder(temporal_processor=TemporalReviewProcessor(temporal_policy="v2")).build(validated)


def test_legacy_constructor_rejects_incompatible_dependencies():
    import pytest
    from app.services.evidence import EvidenceVerifier
    from app.services.pipeline_profile import LEGACY_PROFILE
    from app.services.verified_extraction import VerifiedExtractionService
    legacy_verifier = EvidenceVerifier(provider=object(), provider_name="fake")
    wrong_verifier = EvidenceVerifier(provider=object(), provider_name="fake", prompt_version="evidence-v1.4")
    legacy_processor = TemporalReviewProcessor()
    with pytest.raises(ValueError):
        VerifiedExtractionService(orchestrator=object(), verifier=wrong_verifier, profile=LEGACY_PROFILE)
    with pytest.raises(ValueError):
        VerifiedExtractionService(orchestrator=object(), verifier=legacy_verifier,
                                  temporal_processor=TemporalReviewProcessor(temporal_policy="v2"), profile=LEGACY_PROFILE)
    with pytest.raises(ValueError):
        VerifiedExtractionService(orchestrator=object(), verifier=legacy_verifier, temporal_processor=legacy_processor,
                                  response_builder=ResponseBuilder(), profile=LEGACY_PROFILE)


def test_x53_legacy_recompute_rejects_temporal_policy_state():
    import pytest
    from app.services.validation_models import ResponseConstructionFailure
    from test_temporal_safeguards_v2 import verified
    processor = TemporalReviewProcessor(temporal_policy="v2")
    validated = processor.process(verified("tuần sau"))
    with pytest.raises(ResponseConstructionFailure) as error:
        ResponseBuilder(temporal_processor=TemporalReviewProcessor()).build(validated)
    assert error.value.code == "INVALID_STRUCTURED_OUTPUT"
