from test_grouped_execution_models import prepare
from app.services.grouped_execution_models import RequestExecutionContext


def test_complete_context_preserves_extraction_plan_and_adds_verification():
    plan = prepare(('meeting_summary', 'action_items'))
    context = RequestExecutionContext(plan, verification_required=True)
    assert plan.stages == (('group_a', ('action_items',)), ('group_b', ('meeting_summary',)))
    assert context.execution_stages == (('group_a', ('action_items',)), ('group_b', ('meeting_summary',)), ('verification', ('meeting_summary', 'action_items')))


def test_decision_only_context_binds_decision_verification_stage():
    plan = prepare(('decision_log',))
    context = RequestExecutionContext(plan, verification_required=True)
    assert context.execution_stages == (('group_a', ('decision_log',)), ('verification', ('decision_log',)))


def test_diagnostics_reject_reused_execution_id_with_different_execution_mode():
    from dataclasses import replace
    import pytest
    from test_grouped_execution_models import source, metadata
    from app.services.grouped_execution_models import RequestStageDiagnostics
    plan = prepare(('action_items',))
    complete = RequestExecutionContext(plan, verification_required=True)
    extraction_only = replace(complete, verification_required=False)
    record = metadata(plan, 'group_a', source(plan, 'group_a'), context=extraction_only)
    collector = RequestStageDiagnostics(complete)
    with pytest.raises(ValueError):
        collector.record(record)


def test_verifier_failed_metadata_cannot_claim_success_bindings():
    import pytest
    from datetime import datetime, timezone
    from app.services.grouped_execution_models import GenerationStageMetadata, EffectiveGenerationSettings
    context = RequestExecutionContext(prepare(('action_items',)), verification_required=True)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        GenerationStageMetadata.create(context, 'verification', provider='fake', requested_model_id='m', returned_model_id='m', started_at=now, completed_at=now, token_usage=None, effective_settings=EffectiveGenerationSettings(12288, 0, 'json_object', 60), outcome='failed', error_code='INVALID_STRUCTURED_OUTPUT', failure_category='verdict_schema_invalid', finish_category='stop', verification_binding=b'x' * 32, prompt_binding=b'y' * 32)
