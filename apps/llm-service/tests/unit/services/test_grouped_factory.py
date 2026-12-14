import asyncio
import pytest
from app.core.config import Settings
from app.providers.errors import ProviderConfigurationError
from app.providers.timeout import ProviderTimeoutBound
from app.services.factory import create_grouped_extraction_orchestrator


class Provider:
    async def generate(self, request):
        raise AssertionError('factory must not generate')


def test_factory_is_offline_and_owns_settings_snapshot():
    settings = Settings(openrouter_model='model', openrouter_group_a_max_output_tokens=123)
    provider = Provider()
    engine = create_grouped_extraction_orchestrator(settings, provider=provider, provider_name='custom', model_id='model')
    settings.openrouter_group_a_max_output_tokens = 999
    assert engine._stage_settings['group_a'].max_output_tokens == 123
    assert engine._renderer._budgets['group_a'] == 123


def test_custom_provider_needs_identity_and_model_and_rejects_wrapper():
    settings = Settings(openrouter_model='model')
    for kwargs in ({'provider': Provider()}, {'provider': Provider(), 'provider_name': 'openrouter', 'model_id': 'model'}, {'provider': Provider(), 'provider_name': 'custom'}, {'provider': ProviderTimeoutBound(Provider(), timeout_seconds=1), 'provider_name': 'custom', 'model_id': 'model'}):
        with pytest.raises((ValueError, ProviderConfigurationError)):
            create_grouped_extraction_orchestrator(settings, **kwargs)


def test_unchecked_corrupt_settings_rejected():
    settings = Settings()
    settings.openrouter_group_a_max_output_tokens = True
    with pytest.raises((ValueError, ProviderConfigurationError)):
        create_grouped_extraction_orchestrator(settings)


@pytest.mark.parametrize('changes', [
    {'openrouter_structured_output_mode': 'text'},
    {'openrouter_temperature': 0.5},
    {'openrouter_require_parameters': False},
])
def test_unsupported_openrouter_policy_is_rejected(changes):
    with pytest.raises(ProviderConfigurationError):
        create_grouped_extraction_orchestrator(Settings(**changes))


def test_explicit_model_must_match_configuration():
    with pytest.raises(ProviderConfigurationError):
        create_grouped_extraction_orchestrator(Settings(openrouter_model='model'), provider=Provider(), provider_name='custom', model_id='other')


def test_default_composition_copies_openrouter_settings():
    settings = Settings(openrouter_model='model')
    engine = create_grouped_extraction_orchestrator(settings)
    settings.openrouter_model = 'changed'
    settings.openrouter_require_parameters = False
    assert engine._provider._settings.openrouter_model == 'model'
    assert engine._provider._settings.openrouter_require_parameters is True
    assert engine._stage_settings['group_a'].allow_fallbacks is False


@pytest.mark.parametrize('identity', [True, 42, '', ' custom ', 'custom name'])
def test_invalid_provider_identity_is_sanitized(identity):
    with pytest.raises((ValueError, ProviderConfigurationError)):
        create_grouped_extraction_orchestrator(Settings(openrouter_model='model'), provider=Provider(), provider_name=identity, model_id='model')


def test_openrouter_timeout_type_drift_is_detected_even_when_equal():
    settings = Settings(openrouter_model='model', llm_service_provider_timeout_seconds=1)
    engine = create_grouped_extraction_orchestrator(settings)
    engine._provider._settings.llm_service_provider_timeout_seconds = True
    with pytest.raises(ProviderConfigurationError):
        engine._check_provider_configuration()


def test_openrouter_reasoning_configuration_drift_is_rejected():
    engine = create_grouped_extraction_orchestrator(Settings(openrouter_model='model', openrouter_reasoning_effort='low'))
    engine._provider._settings.openrouter_reasoning_effort = 'high'
    with pytest.raises(ProviderConfigurationError):
        engine._check_provider_configuration()
