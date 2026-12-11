from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.prompts.registry import PromptRegistry, PromptRegistryError


def test_grouped_bundle_versions_and_order():
    registry = PromptRegistry()
    bundle = registry.get_grouped('extract-v1.2', 'group_a', ('action_items',))
    assert (bundle.prompt_version, bundle.candidate_schema_version, bundle.stage) == ('extract-v1.2', 'candidate-v3', 'group_a')
    assert tuple(name for name, _ in bundle.module_templates) == ('action_items',)
    with pytest.raises(FrozenInstanceError):
        bundle.stage = 'group_b'


@pytest.mark.parametrize(('version', 'stage', 'modules'), [
    ('extract-v1.1', 'group_a', ('action_items',)),
    ('extract-v1.2', '../group_a', ('action_items',)),
    ('extract-v1.2', 'group_b', ('action_items',)),
    ('extract-v1.2', 'group_a', ()),
])
def test_invalid_grouped_resources_rejected(version, stage, modules):
    with pytest.raises(PromptRegistryError):
        PromptRegistry().get_grouped(version, stage, modules)


def test_decision_resource_is_registered_for_group_a():
    bundle = PromptRegistry().get_grouped('extract-v1.2', 'group_a', ('decision_log',))
    assert tuple(name for name, _ in bundle.module_templates) == ('decision_log',)
    assert 'finalized' in bundle.module_templates[0][1]


def test_open_issue_resource_covers_lifecycle_and_attribution_rules():
    bundle = PromptRegistry().get_grouped('extract-v1.2', 'group_a', ('open_issues',))
    instructions, = (text for name, text in bundle.module_templates if name == 'open_issues')

    for phrase in ('unresolved at the end of the meeting', 'assignment to investigate',
                   'choosing a solution', 'remaining unresolved scope', 'reopened',
                   'deferred', 'first confirmed person clearly evidenced as raising',
                   'not the person assigned to resolve it', 'severity must be explicit'):
        assert phrase in instructions.lower()


def test_missing_resources_are_rejected(tmp_path: Path):
    with pytest.raises(PromptRegistryError):
        PromptRegistry(template_root=tmp_path).get_grouped('extract-v1.2', 'group_a', ('action_items',))


@pytest.mark.parametrize('resource,content', [
    ('group_a.md', ''),
    ('group_a.md', '${unexpected}'),
    ('system.md', '${output_language}'),
    ('modules/action_items.md', 'Invalid $ syntax'),
])
def test_empty_or_invalid_templates_are_rejected(tmp_path, resource, content):
    from shutil import copytree
    from app.prompts import registry as registry_module
    source = Path(registry_module.__file__).parent / 'extract_v1_2'
    copytree(source, tmp_path / 'extract_v1_2')
    (tmp_path / 'extract_v1_2' / resource).write_text(content)
    with pytest.raises(PromptRegistryError):
        PromptRegistry(template_root=tmp_path).get_grouped('extract-v1.2', 'group_a', ('action_items',))


def test_group_b_and_historical_bundles_are_separate():
    registry = PromptRegistry()
    b = registry.get_grouped('extract-v1.2', 'group_b', ('meeting_summary',))
    assert b.candidate_schema_version == 'candidate-v3'
    assert tuple(name for name, _ in b.module_templates) == ('meeting_summary',)
    assert 'unverified_group_a_hints_json' in b.group_template
    assert registry.get('extract-v1.1').candidate_schema_version == 'candidate-v2'
    assert registry.get_evidence('evidence-v1.4').prompt_version == 'evidence-v1.4'


def test_action_and_summary_instructions_name_schema_fields():
    from app.schemas.candidates import ActionItemCandidateV2, MeetingSummaryCandidate, KeyTopicCandidate
    registry = PromptRegistry()
    action = registry.get_grouped('extract-v1.2', 'group_a', ('action_items',)).module_templates[0][1]
    summary = registry.get_grouped('extract-v1.2', 'group_b', ('meeting_summary',)).module_templates[0][1]
    assert set(ActionItemCandidateV2.model_fields) == {'task', 'owner', 'raw_due_expression', 'priority', 'context', 'source_segment_ids', 'temporal_source_segment_ids', 'temporal_context_candidate'}
    assert all(field in action for field in ActionItemCandidateV2.model_fields)
    assert all(field in summary for field in MeetingSummaryCandidate.model_fields)
    assert all(field in summary for field in KeyTopicCandidate.model_fields)


def test_duplicate_placeholder_rejected(tmp_path):
    from shutil import copytree
    from app.prompts import registry as registry_module
    copytree(Path(registry_module.__file__).parent / 'extract_v1_2', tmp_path / 'extract_v1_2')
    path = tmp_path / 'extract_v1_2/group_a.md'
    path.write_text(path.read_text() + '\n${output_language}')
    with pytest.raises(PromptRegistryError):
        PromptRegistry(template_root=tmp_path).get_grouped('extract-v1.2', 'group_a', ('action_items',))


def test_grouped_prompt_policy_and_exact_enums():
    registry = PromptRegistry()
    action = registry.get_grouped('extract-v1.2', 'group_a', ('action_items',))
    summary = registry.get_grouped('extract-v1.2', 'group_b', ('meeting_summary',))
    system = action.system_template.lower()
    action_text = action.module_templates[0][1].lower()
    summary_text = summary.module_templates[0][1].lower()
    for phrase in ('recognition errors', 'unclear speech', 'corrections',
                   'contradictions', 'source ids', 'distinct artifacts'):
        assert phrase in system
    for phrase in ('participant-to-speaker mapping', 'seniority', 'broad aspirations',
                   'future commitment', 'partial', 'consolidate repeated',
                   'priority must be stated', 'meeting anchor', 'material negation'):
        assert phrase in action_text
    for phrase in ('uncertainty', 'disagreement', 'garbled speech', 'transcript takes precedence'):
        assert phrase in summary_text
    assert 'High, Medium, Low or null' in action.module_templates[0][1]
