from app.prompts.registry import PromptRegistry, validate_grouped_evidence_bundle


def test_v15_resources_are_prepared_without_extraction():
    bundle = PromptRegistry().get_grouped_evidence('evidence-v1.5')
    validate_grouped_evidence_bundle(bundle)
    assert bundle.prompt_version == 'evidence-v1.5'


def test_conflicting_deadline_instruction_requires_same_action_semantics():
    system = PromptRegistry().get_grouped_evidence().system_template

    for text in (
        'use uncertain with conflicting_deadlines only when all of these are established:',
        'its own cited transcript evidence positively grounds the deadline expression',
        'the expression belongs to this exact Action, including its target, scope, occurrence and temporal role',
        'the original wording preserves every material condition, qualifier and negation',
        'the conflicting temporal alternatives genuinely concern the same Action deadline',
        'The remaining uncertainty must concern temporal determination, not grounding, ownership, applicability or semantic meaning',
        'retaining the expression must not misrepresent the established Action commitment',
        'A deadline belonging to a different task, dependency or unrelated event is not this Action\'s conflicting deadline',
        'choose another compatible status and reason according to the evidence',
    ):
        assert text in system

    assert 'Action raw_due_expression: uncertain permits insufficient_context, conflicting_deadlines, conditional_only or dependency_only' in system

from dataclasses import replace
from pathlib import Path
from shutil import copytree
import pytest
from app.prompts.registry import PromptRegistryError


def test_historical_registry_remains_separate():
    registry = PromptRegistry()
    assert registry.get_evidence('evidence-v1.4').prompt_version == 'evidence-v1.4'
    with pytest.raises(PromptRegistryError):
        registry.get_evidence('evidence-v1.5')
    with pytest.raises(PromptRegistryError):
        registry.get_grouped_evidence('evidence-v1.4')


def copied(tmp_path):
    from app.prompts import registry
    copytree(Path(registry.__file__).parent / 'v1_5', tmp_path / 'v1_5')
    return PromptRegistry(template_root=tmp_path)


@pytest.mark.parametrize('change', ['missing', 'empty', 'unknown', 'duplicate', 'missing_slot', 'system_slot', 'invalid'])
def test_invalid_v15_static_resources_rejected(tmp_path, change):
    registry = copied(tmp_path)
    system = tmp_path / 'v1_5/evidence_system.md'
    template = tmp_path / 'v1_5/evidence_verification.md'
    if change == 'missing':
        template.unlink()
    elif change == 'empty':
        template.write_text('')
    elif change == 'unknown':
        template.write_text(template.read_text() + '\n$unexpected')
    elif change == 'duplicate':
        template.write_text(template.read_text() + '\n$claims_json')
    elif change == 'missing_slot':
        template.write_text(template.read_text().replace('$claims_json', 'none'))
    elif change == 'system_slot':
        system.write_text(system.read_text() + '\n$claims_json')
    else:
        template.write_text(template.read_text() + '\n$!')
    with pytest.raises(PromptRegistryError):
        registry.get_grouped_evidence()


def test_prepared_bundle_is_isolated_and_detects_mutation(tmp_path):
    registry = copied(tmp_path)
    bundle = registry.get_grouped_evidence()
    (tmp_path / 'v1_5/evidence_system.md').write_text('changed')
    validate_grouped_evidence_bundle(bundle)
    with pytest.raises(PromptRegistryError):
        replace(bundle, system_template='altered')


def test_semantic_instructions_cover_key_approved_rules():
    system = PromptRegistry().get_grouped_evidence().system_template
    for text in ('Only cited transcript segments', 'Uncited transcript segments', 'whole substantive meaning',
                 'pending at meeting end', 'completed during the meeting', 'cancelled', 'valid conditional commitment',
                 'not automatically the speaker', 'temporal_context', 'Strict Absence', 'conflicting_deadlines',
                 'same_temporal_target', 'N-N, N-B', 'No transitive inference', 'publication transformations',
                 'combined topic and discussion claims must preserve each other',
                 'If one topic adds a material fact or condition the other does not preserve, omit the duplicate edge'):
        assert text in system


def test_prompt_names_exact_kind_values_and_root_shape():
    text = PromptRegistry().get_grouped_evidence().system_template
    assert '"checks"' in text and '"relationships"' in text
    assert 'duplicate, same_temporal_target, conflict' in text


def test_missing_resource_suppresses_sensitive_path_in_traceback(tmp_path):
    import traceback
    secret_root = tmp_path / 'sensitive_path_sentinel'
    with pytest.raises(PromptRegistryError) as error:
        PromptRegistry(template_root=secret_root).get_grouped_evidence()
    assert 'sensitive_path_sentinel' not in ''.join(traceback.format_exception(error.value))
