import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.factory import create_verified_extraction_service
from app.services.pipeline_profile import PipelineProfile


def test_registered_profile_is_not_available_for_composition():
    profile = PipelineProfile('extract-v1.2', 'candidate-v3', 'evidence-v1.5', 'v1.5', 'v2')
    with pytest.raises(ValueError, match='unavailable'):
        create_verified_extraction_service(Settings(), profile=profile)


@pytest.mark.parametrize('values', [
    ('extract-v1.0', 'candidate-v1', 'evidence-v1.3', 'legacy', 'legacy'),
    ('extract-v1.1', 'candidate-v2', 'evidence-v1.4', 'v1.4', 'v2'),
    ('extract-v1.2', 'candidate-v3', 'evidence-v1.5', 'v1.5', 'v2'),
])
def test_approved_tuples_and_mutations(values):
    assert PipelineProfile(*values)
    for index in range(5):
        invalid = list(values)
        invalid[index] = 'invalid'
        with pytest.raises(ValueError):
            PipelineProfile(*invalid)


@pytest.mark.parametrize('field', [
    'openrouter_group_a_max_output_tokens', 'openrouter_group_b_max_output_tokens',
    'openrouter_verifier_max_output_tokens', 'openrouter_combined_max_output_tokens',
])
@pytest.mark.parametrize('value', [True, 0, -1, 1.5, 'abc'])
def test_all_budgets_reject_invalid(field, value):
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def test_settings_defaults_and_environment(monkeypatch):
    for name in ('LLM_SERVICE_PIPELINE_PROFILE', 'OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS',
                 'OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS', 'OPENROUTER_VERIFIER_MAX_OUTPUT_TOKENS'):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert (s.llm_service_pipeline_profile, s.openrouter_group_a_max_output_tokens,
            s.openrouter_group_b_max_output_tokens, s.openrouter_verifier_max_output_tokens,
            s.openrouter_max_output_tokens) == ('temporal', 8192, 8192, 12288, 2048)
    monkeypatch.setenv('OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS', '123')
    monkeypatch.setenv('OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS', '456')
    monkeypatch.setenv('OPENROUTER_VERIFIER_MAX_OUTPUT_TOKENS', '789')
    s = Settings(_env_file=None)
    assert (s.openrouter_group_a_max_output_tokens, s.openrouter_group_b_max_output_tokens,
            s.openrouter_verifier_max_output_tokens, s.openrouter_max_output_tokens) == (123, 456, 789, 2048)
    monkeypatch.setenv('LLM_SERVICE_PIPELINE_PROFILE', 'TEMPORAL')
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_explicit_selection_and_injection():
    from app.application import create_app
    from app.services.pipeline_profile import LEGACY_PROFILE, TEMPORAL_PROFILE
    settings = Settings(llm_service_pipeline_profile='four_module')
    assert create_app(settings=settings, profile=TEMPORAL_PROFILE).state.extraction_service._profile == TEMPORAL_PROFILE
    legacy = create_app(settings=settings, profile=LEGACY_PROFILE).state.extraction_service
    assert legacy._profile == LEGACY_PROFILE
    with pytest.raises(ValueError, match='match'):
        create_app(settings=settings, profile=TEMPORAL_PROFILE, extraction_service=legacy)
    with pytest.raises(ValueError, match='unavailable'):
        create_app(settings=settings)


def test_historical_identity_rejects_new_profile():
    from types import SimpleNamespace
    from app.services.pipeline_profile import FOUR_MODULE_PROFILE
    from evaluation.provenance import ProvenanceError, build_runtime_identity
    with pytest.raises(ProvenanceError, match='temporal profile'):
        build_runtime_identity(Settings(), service=SimpleNamespace(_profile=FOUR_MODULE_PROFILE))


def test_import_evaluation_with_unavailable_production_selector():
    import os
    import subprocess
    import sys
    env = {'PATH': os.environ.get('PATH', ''), 'LLM_SERVICE_PIPELINE_PROFILE': 'four_module'}
    subprocess.run([sys.executable, '-c', 'import sys; import evaluation.runtime; assert "app.main" not in sys.modules'], env=env, check=True)


def test_evaluation_explicit_temporal(monkeypatch):
    from evaluation.runtime import create_evaluation_app
    monkeypatch.setattr('evaluation.runtime.build_runtime_identity', lambda settings, *, service, require_clean: {'profile': service._profile.extraction})
    app = create_evaluation_app(settings=Settings(llm_service_pipeline_profile='four_module'))
    assert app.state.extraction_service._profile.extraction == 'extract-v1.1'


def test_composition_never_generates():
    from app.services.pipeline_profile import LEGACY_PROFILE, FOUR_MODULE_PROFILE, TEMPORAL_PROFILE

    class Provider:
        def __init__(self):
            self.calls = 0

        async def generate(self, request):
            self.calls += 1
            raise AssertionError('generation during composition')

    provider = Provider()
    for profile in (LEGACY_PROFILE, TEMPORAL_PROFILE):
        create_verified_extraction_service(Settings(), profile=profile, provider=provider, provider_name='fake')
    with pytest.raises(ValueError, match='unavailable'):
        create_verified_extraction_service(Settings(), profile=FOUR_MODULE_PROFILE, provider=provider, provider_name='fake')
    assert provider.calls == 0


@pytest.mark.parametrize('values', [
    ('extract-v1.2', 'candidate-v3', 'evidence-v1.4', 'v1.5', 'v2'),
    ('extract-v1.2', 'candidate-v3', 'evidence-v1.5', 'v1.5', 'legacy'),
])
def test_hybrid_profiles_rejected(values):
    with pytest.raises(ValueError):
        PipelineProfile(*values)


@pytest.mark.parametrize('profile_name', ['legacy', 'temporal'])
@pytest.mark.parametrize('modules', [frozenset({'decision_log'}), frozenset({'meeting_summary', 'timeline_events'}), frozenset({'unknown'})])
def test_factory_rejects_incompatible_capabilities(profile_name, modules):
    from app.services.preflight import ExtractionPreflight
    from app.services.pipeline_profile import LEGACY_PROFILE, TEMPORAL_PROFILE
    profile = {'legacy': LEGACY_PROFILE, 'temporal': TEMPORAL_PROFILE}[profile_name]
    preflight = ExtractionPreflight(prompt_version=profile.extraction, supported_modules=modules)
    with pytest.raises(ValueError, match='capabilit'):
        create_verified_extraction_service(Settings(), profile=profile, preflight=preflight)


@pytest.mark.parametrize('selector', ['legacy', 'temporal'])
@pytest.mark.parametrize('modules', [frozenset(), frozenset({'meeting_summary'}), frozenset({'action_items'}), frozenset({'meeting_summary', 'action_items'})])
def test_factory_preserves_historical_subsets(selector, modules):
    from app.services.preflight import ExtractionPreflight
    profile_version = {'legacy': 'extract-v1.0', 'temporal': 'extract-v1.1'}[selector]
    preflight = ExtractionPreflight(prompt_version=profile_version, supported_modules=modules)
    service = create_verified_extraction_service(Settings(llm_service_pipeline_profile=selector), preflight=preflight)
    assert service._orchestrator._preflight is preflight
    assert preflight._supported_modules == modules


def test_candidate_factory_rejects_expanded_capabilities_before_provider_selection(monkeypatch):
    from app.services.factory import create_candidate_orchestrator
    from app.services.preflight import ExtractionPreflight
    def forbidden(*args, **kwargs):
        raise AssertionError('provider selected')
    monkeypatch.setattr('app.services.factory._select_provider', forbidden)
    with pytest.raises(ValueError, match='capabilit'):
        create_candidate_orchestrator(Settings(), preflight=ExtractionPreflight(supported_modules=frozenset({'decision_log'})))


def test_verified_factory_rejects_capabilities_before_provider_selection(monkeypatch):
    from app.services.preflight import ExtractionPreflight
    def forbidden(*args, **kwargs):
        raise AssertionError('provider selected')
    monkeypatch.setattr('app.services.factory._select_provider', forbidden)
    preflight = ExtractionPreflight(prompt_version='extract-v1.1', supported_modules=frozenset({'decision_log'}))
    with pytest.raises(ValueError, match='capabilit'):
        create_verified_extraction_service(Settings(), preflight=preflight)


def test_four_module_selector_replaces_six_module():
    assert Settings(_env_file=None, llm_service_pipeline_profile='four_module').llm_service_pipeline_profile == 'four_module'
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_service_pipeline_profile='six_module')
