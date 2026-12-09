import itertools
import json
from pathlib import Path

import pytest

from app.schemas.request import ExtractionRequest
from app.services.grouped_planning import GroupedExtractionPlan, plan_group_masks
from app.services.preflight import UnsupportedExtractionCapabilityError

FIXTURE = Path(__file__).parents[2] / 'fixtures/requests/summary_actions_request.json'
A = ('decision_log', 'open_issues', 'action_items')
B = ('follow_up_items', 'timeline_events', 'meeting_summary')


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
    with pytest.raises(UnsupportedExtractionCapabilityError):
        GroupedExtractionPlan.prepare(request_for(['decision_log']))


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
    for modules in (['action_items'], ['meeting_summary'], ['meeting_summary', 'action_items']):
        assert GroupedExtractionPlan.prepare(request_for(modules)).stages
    request = request_for(['meeting_summary'])
    request.meeting.duration_seconds = 0.1
    request.transcript.segments = [request.transcript.segments[0].model_copy(update={'start': 0.0, 'end': 0.1})]
    with pytest.raises(SummaryDurationNotRepresentableError):
        GroupedExtractionPlan.prepare(request)


@pytest.mark.parametrize('subset', [s for n in range(1, 7) for s in itertools.combinations(A + B, n) if not set(s) <= {'action_items', 'meeting_summary'}])
def test_development_capability_rejects_unsupported_subsets(subset):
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
