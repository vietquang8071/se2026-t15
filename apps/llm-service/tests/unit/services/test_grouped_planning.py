import itertools
import json
from pathlib import Path

import pytest

from app.schemas.request import ExtractionRequest
from app.services.grouped_planning import GroupedExtractionPlan, plan_group_masks
from app.services.preflight import UnsupportedExtractionCapabilityError

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
A = ('decision_log', 'open_issues', 'action_items')
B = ('meeting_summary',)


def request_for(modules):
    data = json.loads(FIXTURE.read_text())
    data['extraction']['requested_modules'] = list(modules)
    return ExtractionRequest.model_validate(data)


@pytest.mark.parametrize('subset', [s for n in range(1, 7) for s in itertools.combinations(A + B, n)])
def test_planning_all_masks(subset):
    expected = tuple((stage, tuple(m for m in group if m in subset)) for stage, group in [('group_a', A), ('group_b', B)] if set(group) & set(subset))
    assert plan_group_masks(request_for(reversed(subset))) == expected


def test_plan_is_snapshot_and_capabilities_are_restricted():
    request = request_for(['action_items'])
    plan = GroupedExtractionPlan.prepare(request)
    request.extraction.requested_modules.append('meeting_summary')
    assert plan.request.extraction.requested_modules == ['action_items']
    copy = plan.request
    copy.request_id = 'changed'
    assert plan.request_id != 'changed'
    assert GroupedExtractionPlan.prepare(request_for(['decision_log'])).stages == (('group_a', ('decision_log',)),)
    assert GroupedExtractionPlan.prepare(request_for(['open_issues'])).stages == (('group_a', ('open_issues',)),)


def test_plan_rejects_tampered_stages_and_profile():
    from dataclasses import replace
    from app.services.pipeline_profile import TEMPORAL_PROFILE
    plan = GroupedExtractionPlan.prepare(request_for(['action_items']))
    with pytest.raises(ValueError):
        replace(plan, stages=(('group_b', ('action_items',)),))
    with pytest.raises(ValueError):
        replace(plan, profile=TEMPORAL_PROFILE)


def test_summary_duration_and_supported_combinations():
    from app.services.preflight import SummaryDurationNotRepresentableError
    for modules in (['action_items'], ['meeting_summary'], ['decision_log'], ['open_issues'],
                    ['meeting_summary', 'action_items'], ['meeting_summary', 'decision_log'],
                    ['meeting_summary', 'open_issues'], ['action_items', 'decision_log'],
                    ['action_items', 'open_issues'], ['decision_log', 'open_issues'],
                    ['meeting_summary', 'action_items', 'decision_log'],
                    ['meeting_summary', 'action_items', 'open_issues'],
                    ['meeting_summary', 'decision_log', 'open_issues'],
                    ['action_items', 'decision_log', 'open_issues'],
                    ['meeting_summary', 'action_items', 'decision_log', 'open_issues']):
        assert GroupedExtractionPlan.prepare(request_for(modules)).stages
    request = request_for(['meeting_summary'])
    request.meeting.duration_seconds = 0.1
    request.transcript.segments = [request.transcript.segments[0].model_copy(update={'start': 0.0, 'end': 0.1})]
    with pytest.raises(SummaryDurationNotRepresentableError):
        GroupedExtractionPlan.prepare(request)


@pytest.mark.parametrize('subset', [('follow_up_items',), ('timeline_events',),
                                    ('open_issues', 'follow_up_items'),
                                    ('open_issues', 'timeline_events')])
def test_development_capability_rejects_deferred_modules(subset):
    with pytest.raises(UnsupportedExtractionCapabilityError):
        GroupedExtractionPlan.prepare(request_for(subset))


@pytest.mark.parametrize('modules,stages', [
    (['action_items'], ('group_a',)),
    (['meeting_summary'], ('group_b',)),
    (['meeting_summary', 'action_items'], ('group_a', 'group_b')),
])
def test_plan_checks_static_resources_for_all_stages(modules, stages):
    from app.prompts.registry import PromptRegistry
    class RecordingRegistry(PromptRegistry):
        def __init__(self):
            super().__init__()
            self.calls = []
        def get_grouped(self, version, stage, mask):
            self.calls.append(stage)
            return super().get_grouped(version, stage, mask)
    registry = RecordingRegistry()
    GroupedExtractionPlan.prepare(request_for(modules), registry=registry)
    assert tuple(registry.calls) == stages


def test_plan_rejects_missing_static_resource(tmp_path):
    from app.prompts.registry import PromptRegistry
    from app.services.preflight import PromptPreparationError
    with pytest.raises(PromptPreparationError):
        GroupedExtractionPlan.prepare(request_for(['action_items']), registry=PromptRegistry(template_root=tmp_path))


def test_both_group_readiness_fails_if_second_stage_missing(tmp_path):
    from pathlib import Path
    from shutil import copytree
    from app.prompts import registry as registry_module
    from app.prompts.registry import PromptRegistry
    from app.services.preflight import PromptPreparationError
    copytree(Path(registry_module.__file__).parent / 'extract_v1_2', tmp_path / 'extract_v1_2')
    (tmp_path / 'extract_v1_2/group_b.md').unlink()
    with pytest.raises(PromptPreparationError):
        GroupedExtractionPlan.prepare(request_for(['action_items', 'meeting_summary']), registry=PromptRegistry(template_root=tmp_path))


def test_prepared_bundles_survive_template_changes_and_do_not_reload(tmp_path, monkeypatch):
    from shutil import copytree
    from app.core.config import Settings
    from app.prompts import registry as registry_module
    from app.prompts.grouped_renderer import GroupedPromptRenderer
    from app.prompts.registry import PromptRegistry
    from app.services.preflight import PromptPreparationError

    root = tmp_path / 'extract_v1_2'
    copytree(Path(registry_module.__file__).parent / 'extract_v1_2', root)
    (root / 'system.md').write_text('Custom trusted instructions.')
    registry = PromptRegistry(template_root=tmp_path)
    request = request_for(['action_items'])
    plan = GroupedExtractionPlan.prepare(request, registry=registry)
    bundle = plan.bundles[0]
    (root / 'system.md').unlink()
    monkeypatch.setattr(registry, 'get_grouped', lambda *args: pytest.fail('render must not load resources'))
    rendered = GroupedPromptRenderer(Settings()).render(plan, bundle)
    assert rendered.provider_request.messages[0].content == 'Custom trusted instructions.'
    with pytest.raises(PromptPreparationError):
        GroupedExtractionPlan.prepare(request, registry=PromptRegistry(template_root=tmp_path))


def test_plan_validates_resource_set_and_summary_duration_on_replacement():
    from dataclasses import replace
    from app.services.pipeline_profile import FOUR_MODULE_PROFILE

    plan = GroupedExtractionPlan.prepare(request_for(['action_items', 'meeting_summary']))
    for bundles in ((), plan.bundles[:1], plan.bundles[::-1], plan.bundles + plan.bundles[:1]):
        with pytest.raises(ValueError):
            replace(plan, bundles=bundles)
    data = json.loads(plan._request_json)
    data['meeting']['duration_seconds'] = 0.1
    data['transcript']['segments'] = [dict(data['transcript']['segments'][0], start=0, end=0.1)]
    request_json = json.dumps(data)
    digest = GroupedExtractionPlan._digest(request_json, FOUR_MODULE_PROFILE, plan.stages, plan.bundles)
    with pytest.raises(ValueError):
        GroupedExtractionPlan(request_json, FOUR_MODULE_PROFILE, plan.stages, plan.bundles, digest)


def test_mutated_prepared_bundle_is_detected():
    plan = GroupedExtractionPlan.prepare(request_for(['action_items']))
    object.__setattr__(plan.bundles[0], 'system_template', 'tampered')
    with pytest.raises(ValueError):
        plan.validate()


@pytest.mark.parametrize('mutation', ['top_extra', 'nested_extra', 'segment_type', 'participant_type', 'tuple_modules'])
def test_unchecked_request_mutations_rejected_without_sensitive_data(mutation):
    request = request_for(['action_items'])
    request.transcript.segments[0].text = 'PRIVATE_SENTINEL'
    if mutation == 'top_extra':
        request = request.model_copy(update={'extra_field': 'bad'})
    elif mutation == 'nested_extra':
        request.meeting = request.meeting.model_copy(update={'extra_field': 'bad'})
    elif mutation == 'segment_type':
        request.transcript.segments[0].start = 'bad'
    elif mutation == 'tuple_modules':
        request.extraction.requested_modules = ('action_items',)
    else:
        request.meeting.participants[0].speaker_ids = 'bad'
    with pytest.raises(ValueError) as exc:
        GroupedExtractionPlan.prepare(request)
    assert 'PRIVATE_SENTINEL' not in str(exc.value)


def test_date_and_original_module_order_preserved():
    request = request_for(['meeting_summary', 'action_items'])
    plan = GroupedExtractionPlan.prepare(request)
    assert plan.request.meeting.anchor_date.isoformat() == '2026-10-05'
    assert plan.request.extraction.requested_modules == ['meeting_summary', 'action_items']


def test_replacing_plan_with_another_resource_snapshot_is_rejected(tmp_path):
    from dataclasses import replace
    from shutil import copytree
    from app.prompts import registry as registry_module
    from app.prompts.registry import PromptRegistry

    request = request_for(['action_items'])
    original = GroupedExtractionPlan.prepare(request)
    root = tmp_path / 'extract_v1_2'
    copytree(Path(registry_module.__file__).parent / 'extract_v1_2', root)
    (root / 'system.md').write_text('Different trusted instructions.')
    other = GroupedExtractionPlan.prepare(request, registry=PromptRegistry(template_root=tmp_path))
    with pytest.raises(ValueError):
        replace(original, bundles=other.bundles)


def test_snapshot_rejects_dates_in_text_fields():
    from datetime import date

    for field in ('transcript', 'participant'):
        request = request_for(['action_items'])
        if field == 'transcript':
            request.transcript.segments[0].text = date(2026, 1, 1)
        else:
            request.meeting.participants[0].display_name = date(2026, 1, 1)
        with pytest.raises(ValueError, match='Invalid grouped request'):
            GroupedExtractionPlan.prepare(request)
