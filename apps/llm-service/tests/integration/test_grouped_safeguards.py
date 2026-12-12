import asyncio
import json
from dataclasses import replace

import pytest

from app.core.config import Settings
from app.providers.models import ProviderResult, ProviderUsage
from app.services.factory import create_grouped_verification_orchestrator
from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
from app.services.grouped_safeguards import GroupedPublicationSafeguardProcessor
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure
from test_grouped_execution import action, request
from test_grouped_verification import Provider


class Scripted(Provider):
    def __init__(self, actions, statuses, relationships=(), decisions=None, issues=None):
        super().__init__()
        self.actions, self.statuses, self.decisions, self.issues = actions, statuses, decisions, issues
        self.relationships = relationships

    async def generate(self, value):
        if value.messages[1].content.startswith('Request context (untrusted JSON):'):
            result = await super().generate(value)
            data = json.loads(result.content)
            for check in data['checks']:
                if check['claim_id'].endswith('.raw_due_expression'):
                    check['reference_kind'], check['temporal_orientation'] = 'meeting_anchor', 'future'
                check.update(self.statuses.get(check['claim_id'], {}))
            data['relationships'] = list(self.relationships)
            result.content = json.dumps(data)
            return result
        self.calls.append(value)
        modules = json.loads(next(line for line in value.messages[1].content.splitlines()
                                  if line.startswith('Requested modules: ')).split(': ', 1)[1])
        if 'meeting_summary' in modules:
            payload = {'meeting_summary': {'overview': 'summary', 'source_segment_ids': ['seg-a1'], 'key_topics': []}}
        else:
            payload = {'decision_log': self.decisions if 'decision_log' in modules else None,
                       'open_issues': self.issues if 'open_issues' in modules else None,
                       'action_items': self.actions if 'action_items' in modules else None}
        return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=0, output_tokens=2))


def setup(actions, text, statuses=None, relationships=(), decisions=None, modules=None, issues=None, registry=None):
    modules = modules or (['open_issues'] if issues is not None else ['decision_log'] if decisions is not None else ['action_items'])
    provider = Scripted(actions, statuses or {}, relationships, decisions, issues)
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model', registry=registry)
    req = request(modules, text)
    from datetime import date
    req.meeting.anchor_date = date(2026, 12, 7)
    req.meeting.timezone = 'Asia/Ho_Chi_Minh'
    verified = asyncio.run(coordinator.run(req))
    return provider, GroupedMandatoryPublicationProcessor().process(verified)


def decision(value='Use PostgreSQL'):
    return {'decision': value, 'rationale': 'For persistence', 'alternatives_considered': 'SQLite',
            'source_segment_ids': ['seg-a1']}


def issue(value='Database timeout remains unresolved', raised_by=None, blocker_severity=None):
    return {'issue_or_question': value, 'raised_by': raised_by, 'blocker_severity': blocker_severity,
            'source_segment_ids': ['seg-a1']}


def dated(raw):
    candidate = action('finish report')
    candidate['raw_due_expression'] = raw
    candidate['temporal_source_segment_ids'] = ['seg-a1']
    return candidate


@pytest.mark.parametrize('raw,expected', [('Thứ Sáu', ('exact_date', '2026-12-11', None, None)), ('Tuần sau', ('date_range', None, '2026-12-14', '2026-12-20')), ('2026-02-31', ('unresolved', None, None, None)), ('Trước thứ Sáu', ('unresolved', None, None, None))])
def test_temporal_processing(raw, expected):
    provider, mandatory = setup([dated(raw)], raw)
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    output = result.actions[0]
    resolution = output.temporal.resolution
    assert (resolution.status, resolution.resolved_date, resolution.start_date, resolution.end_date) == expected
    assert resolution.source_segment_ids == ('seg-a1',)
    assert output.raw_due_expression == raw
    assert len(provider.calls) == 2
    result.validate()


def test_uncertain_conflicting_deadline_is_retained_as_unresolved():
    raw = '2026-12-15 hoặc 2026-12-20'
    candidate = dated(raw)
    candidate['task'] = 'Hoàn tất báo cáo'
    provider, mandatory = setup([candidate], f'Nam cam kết hoàn tất báo cáo; hạn của báo cáo là {raw}, chưa thống nhất.', {
        'actions[0].raw_due_expression': {
            'status': 'uncertain',
            'reason': 'conflicting_deadlines',
        },
    })

    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('conflicting deadline uncertainty must not invoke calendar resolution')

    result = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)

    item = result.actions[0]
    assert item.raw_due_expression == raw
    assert (
        item.temporal.resolution.status,
        item.temporal.resolution.resolved_date,
        item.temporal.resolution.start_date,
        item.temporal.resolution.end_date,
        item.temporal.resolution.needs_review,
        item.temporal.resolution.source_segment_ids,
    ) == ('unresolved', None, None, None, True, ('seg-a1',))
    assert item.temporal.context_source_ids == ()
    assert item.temporal_review_reasons == (
        'temporal_unresolved', 'conflicting_statements', 'claim_uncertain',
    )
    assert len(provider.calls) == 2


@pytest.mark.parametrize(('text', 'status', 'reason', 'expected_review'), [
    ('Nam cam kết gửi báo cáo; hạn của migration task khác là 2026-12-15 hoặc 2026-12-20.', 'unsupported', None, 'evidence_unverified'),
    ('Nam cam kết gửi báo cáo sau khi nhà cung cấp giao hàng; deadline của nhà cung cấp là 2026-12-15 hoặc 2026-12-20.', 'unsupported', 'dependency_only', 'evidence_unverified'),
    ('Nam sẽ hoàn tất báo cáo và migration; raw 2026-12-15 hoặc 2026-12-20 chưa rõ thuộc việc nào.', 'uncertain', 'insufficient_context', 'claim_uncertain'),
    ('Nam chỉ gửi báo cáo nếu QA phê duyệt; raw 2026-12-15 hoặc 2026-12-20.', 'unsupported', 'conditional_only', 'evidence_unverified'),
    ('Nam không cam kết gửi báo cáo vào 2026-12-15 hoặc 2026-12-20.', 'unsupported', 'negated', 'evidence_unverified'),
])
def test_unestablished_conflicting_deadline_semantics_are_safely_cleared(text, status, reason, expected_review):
    raw = '2026-12-15 hoặc 2026-12-20'
    _, mandatory = setup([dated(raw)], text, {
        'actions[0].raw_due_expression': {'status': status, 'reason': reason},
    })

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    assert result.actions[0].raw_due_expression is None
    assert result.actions[0].temporal is None
    assert expected_review in result.actions[0].review_reasons


def test_conflict_resource_without_exact_authorization_does_not_retain_expression():
    from app.prompts.registry import GroupedEvidencePromptBundle, PromptRegistry, _evidence_digest

    class Unapproved(PromptRegistry):
        def get_grouped_evidence(self, prompt_version='evidence-v1.5'):
            bundle = super().get_grouped_evidence(prompt_version)
            system = bundle.system_template.replace(
                'the conflicting temporal alternatives genuinely concern the same Action deadline',
                'conflicting dates occur somewhere in the transcript',
            )
            assert system != bundle.system_template
            return GroupedEvidencePromptBundle(
                bundle.prompt_version,
                system,
                bundle.verification_template,
                _evidence_digest(bundle.prompt_version, system, bundle.verification_template),
            )

    raw = '2026-12-15 hoặc 2026-12-20'
    provider, mandatory = setup(
        [dated(raw)],
        f'Nam cam kết hoàn tất báo cáo; hạn do nhóm chưa thống nhất là {raw}.',
        {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'conflicting_deadlines'}},
        registry=Unapproved(),
    )

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    assert result.actions[0].raw_due_expression is None
    assert result.actions[0].temporal is None
    assert len(provider.calls) == 2


def test_unsupported_action_core_is_rejected_when_deadline_is_not_publishable():
    candidate = dated('2026-12-15')
    candidate['task'] = 'Send the report'
    with pytest.raises(EvidenceVerificationFailure) as error:
        setup([candidate], 'Nam may send the report only if QA approves before 2026-12-15.', {
            'actions[0].task': {'status': 'unsupported', 'reason': None},
            'actions[0].raw_due_expression': {'status': 'unsupported', 'reason': 'conditional_only'},
        })
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_uncertain_conflicting_deadline_without_own_raw_span_is_cleared():
    raw = '2026-12-15 hoặc 2026-12-20'
    _, mandatory = setup([dated(raw)], 'No deadline was stated.', {
        'actions[0].raw_due_expression': {
            'status': 'uncertain',
            'reason': 'conflicting_deadlines',
        },
    })

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    item = result.actions[0]
    assert item.raw_due_expression is None
    assert item.temporal is None
    assert 'claim_uncertain' in item.review_reasons
    assert 'temporal_unresolved' not in item.review_reasons


def test_supported_span_mismatch_rejects_without_resolver():
    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('must not resolve')
    _, mandatory = setup([dated('Thứ Sáu'), action('other')], 'nothing')
    result = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)
    assert result.eligible_target_ids == ('actions[1]',)
    assert result.dispositions[0].cause == 'raw_evidence_invalid'


def test_owner_uncertain_is_cleared_and_tampering_rejected():
    candidate = action('work')
    candidate['owner'] = 'Nam'
    _, mandatory = setup([candidate], 'work', {'actions[0].owner': {'status': 'uncertain', 'reason': None}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.actions[0].owner is None
    assert 'owner_unconfirmed' in result.actions[0].review_reasons
    assert 'claim_uncertain' in result.actions[0].review_reasons
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, eligible_target_ids=())
    assert error.value.code == 'INTERNAL_ERROR'


def test_partial_date_uses_own_verified_context():
    candidate = dated('Ngày 15')
    candidate['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a1']}
    _, mandatory = setup([candidate], 'Ngày 15 tháng 12 năm 2026')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    temporal = result.actions[0].temporal
    assert temporal.resolution.resolved_date == '2026-12-15'
    assert temporal.resolution.source_segment_ids == ('seg-a1',)
    assert temporal.context_source_ids == ('seg-a1',)


def test_missing_context_and_ineligible_orientation_do_not_call_resolver():
    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('must not resolve')
    for raw, statuses in [('Ngày 15', {}), ('Thứ Sáu', {'actions[0].raw_due_expression': {'reference_kind': 'other_reference'}})]:
        _, mandatory = setup([dated(raw)], raw, statuses)
        result = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)
        assert result.actions[0].temporal.resolution.status == 'unresolved'


def test_unsupported_raw_is_cleared_without_resolver():
    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('must not resolve')
    _, mandatory = setup([dated('Thứ Sáu')], 'Thứ Sáu', {'actions[0].raw_due_expression': {'status': 'unsupported', 'reason': 'dependency_only'}})
    result = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)
    item = result.actions[0]
    assert item.raw_due_expression is item.temporal is None
    assert 'evidence_unverified' in item.review_reasons


def test_all_raw_mismatch_fails_completeness():
    _, mandatory = setup([dated('Thứ Sáu')], 'no match')
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_original_empty_actions_remain_verified_empty():
    _, mandatory = setup([], 'nothing')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.verified_empty_actions is True
    assert result.actions == result.eligible_target_ids == result.dispositions == ()


def test_unsupported_owner_still_in_task_rejects_action():
    candidate = action('Nam completes report')
    candidate['owner'] = 'Nam'
    _, mandatory = setup([candidate, action('other')], 'work', {'actions[0].owner': {'status': 'unsupported', 'reason': None}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.eligible_target_ids == ('actions[1]',)
    assert result.dispositions[0].cause == 'unsafe_optional_removal'
    assert result.dispositions[0].basis_claim_ids == ('actions[0].owner',)


def test_altered_temporal_snapshot_rejected():
    _, mandatory = setup([dated('Thứ Sáu')], 'Thứ Sáu')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    wrong_resolution = replace(result.actions[0].temporal.resolution, resolved_date='2026-12-12')
    wrong_temporal = replace(result.actions[0].temporal, resolution=wrong_resolution)
    wrong_action = replace(result.actions[0], temporal=wrong_temporal)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, actions=(wrong_action,))
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('context_status,reason,expected', [
    ('unsupported', None, ('temporal_unresolved',)),
    ('uncertain', None, ('temporal_unresolved', 'claim_uncertain')),
    ('uncertain', 'conflicting_deadlines', ('temporal_unresolved', 'conflicting_statements', 'claim_uncertain')),
])
def test_context_review_contributions(context_status, reason, expected):
    candidate = dated('Ngày 15')
    candidate['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a1']}
    _, mandatory = setup([candidate], 'Ngày 15 tháng 12 năm 2026', {'actions[0].temporal_context': {'status': context_status, 'reason': reason}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.actions[0].temporal.resolution.status == 'unresolved'
    assert result.actions[0].temporal_review_reasons == expected
    assert result.actions[0].temporal.resolution.source_segment_ids == ('seg-a1',)


def test_original_indexes_and_prior_dispositions_preserved():
    invalid = action('invalid', 'missing')
    _, mandatory = setup([invalid, action('cancelled'), action('valid')], 'work', {'actions[1].task': {'status': 'unsupported', 'reason': 'cancelled'}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.eligible_target_ids == ('actions[2]',)
    assert tuple(d.kind for d in result.dispositions) == ('source_invalid', 'lifecycle_excluded')
    assert result.dispositions == mandatory.dispositions
    assert result.actions[0].target_id == 'actions[2]'


def test_review_order_and_safe_priority_removal():
    candidate = action('work')
    candidate['priority'] = 'High'
    _, mandatory = setup([candidate], 'work', {'actions[0].priority': {'status': 'unsupported', 'reason': None}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.actions[0].priority is None
    assert result.actions[0].review_reasons == ('owner_unconfirmed', 'evidence_unverified')


def test_public_response_builder_rejects_safeguarded_state():
    from app.services.response_builder import ResponseBuilder
    from app.services.validation_models import ResponseConstructionFailure
    _, mandatory = setup([action('work')], 'work')
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder().build(state)


def test_context_uses_ordered_union_of_own_sources():
    candidate = dated('Ngày 15')
    candidate['source_segment_ids'] = ['seg-a1', 'seg-a2']
    candidate['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a2']}
    _, mandatory = setup([candidate], 'Ngày 15')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    temporal = result.actions[0].temporal
    assert temporal.resolution.resolved_date == '2026-12-15'
    assert temporal.resolution.source_segment_ids == ('seg-a1', 'seg-a2')
    assert temporal.expression_source_ids == ('seg-a1',)
    assert temporal.context_source_ids == ('seg-a2',)


@pytest.mark.parametrize('modules,count', [(['action_items'], 2), (['meeting_summary'], 2), (['action_items','meeting_summary'], 3)])
def test_composition_adds_no_generation_calls(modules, count):
    from test_grouped_verification import Provider
    provider = Provider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(modules)))
    before = verified.stage_metadata, verified.token_usage, verified.relationships
    mandatory = GroupedMandatoryPublicationProcessor().process(verified)
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    state.validate()
    assert len(provider.calls) == count
    assert (verified.stage_metadata, verified.token_usage, verified.relationships) == before


def test_substituted_mandatory_attempt_rejected():
    _, mandatory = setup([action('work')], 'work')
    _, other = setup([action('work')], 'work')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(result, mandatory=other)
    assert error.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize(('name', 'status', 'reason', 'expected'), [
    ('rationale', 'uncertain', None, 'claim_uncertain'),
    ('alternatives_considered', 'unsupported', 'superseded', 'evidence_unverified'),
])
def test_decision_optional_values_are_safely_cleared_with_ordered_review(name, status, reason, expected):
    _, mandatory = setup([], 'Use PostgreSQL', {f'decisions[0].{name}': {'status': status, 'reason': reason}},
                         decisions=[decision()])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    item, = result.decisions
    assert getattr(item, name) is None
    assert item.review_reasons == (expected,)
    other = 'alternatives_considered' if name == 'rationale' else 'rationale'
    assert getattr(item, other) == decision()[other]


def test_supported_decision_optional_values_are_preserved():
    _, mandatory = setup([], 'Use PostgreSQL', decisions=[decision()])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    item, = result.decisions
    assert (item.decision, item.rationale, item.alternatives_considered, item.review_reasons) == (
        'Use PostgreSQL', 'For persistence', 'SQLite', ())


@pytest.mark.parametrize(('name', 'status', 'reason', 'expected'), [
    ('raised_by', 'uncertain', 'insufficient_context', 'claim_uncertain'),
    ('raised_by', 'unsupported', 'negated', 'evidence_unverified'),
    ('blocker_severity', 'uncertain', 'conflicting_statements', 'claim_uncertain'),
    ('blocker_severity', 'unsupported', 'superseded', 'evidence_unverified'),
])
def test_issue_optional_values_are_safely_cleared_with_ordered_review(name, status, reason, expected):
    candidate = issue(raised_by='Lan', blocker_severity='High')
    _, mandatory = setup([], 'Database timeout remains unresolved',
        {f'issues[0].{name}': {'status': status, 'reason': reason}}, issues=[candidate])

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    item, = result.issues
    assert getattr(item, name) is None
    assert item.review_reasons == (expected,)
    other = 'blocker_severity' if name == 'raised_by' else 'raised_by'
    assert getattr(item, other) == candidate[other]


def test_issue_supported_optional_values_are_preserved_and_null_raiser_is_reviewed():
    _, mandatory = setup([], 'Database timeout remains unresolved',
        issues=[issue(raised_by='Lan', blocker_severity='High')])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    item, = result.issues
    assert (item.raised_by, item.blocker_severity, item.review_reasons) == ('Lan', 'High', ())

    _, mandatory = setup([], 'Database timeout remains unresolved', issues=[issue()])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.issues[0].review_reasons == ('claim_uncertain',)


@pytest.mark.parametrize(('removed', 'retained'), [('raised_by', 'blocker_severity'),
                                                    ('blocker_severity', 'raised_by')])
def test_issue_optional_removal_cannot_leave_assertion_in_another_field(removed, retained):
    candidate = issue(raised_by='Low', blocker_severity='Low')
    _, mandatory = setup([], 'Database timeout remains unresolved',
        {f'issues[0].{removed}': {'status': 'unsupported', 'reason': None}}, issues=[candidate])

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    assert result.eligible_target_ids == ()
    assert result.dispositions[0].cause == 'unsafe_optional_removal'
    assert result.dispositions[0].basis_claim_ids == (f'issues[0].{removed}',)


def test_issue_simultaneous_optional_clearing_uses_complete_removal_plan():
    candidate = issue(raised_by='Lan', blocker_severity='High')
    _, mandatory = setup([], 'Database timeout remains unresolved', {
        'issues[0].raised_by': {'status': 'unsupported', 'reason': None},
        'issues[0].blocker_severity': {'status': 'uncertain', 'reason': 'insufficient_context'},
    }, issues=[candidate])

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    item, = result.issues
    assert (item.raised_by, item.blocker_severity) == (None, None)
    assert item.review_reasons == ('evidence_unverified', 'claim_uncertain')


def test_decision_optional_clear_cannot_remove_text_repeated_in_core():
    candidate = decision('Use PostgreSQL because For persistence')
    _, mandatory = setup([], 'Use PostgreSQL because For persistence',
        {'decisions[0].rationale': {'status': 'unsupported', 'reason': None}},
        decisions=[candidate, decision('Use SQLite')])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.eligible_target_ids == ('decisions[1]',)
    assert result.dispositions[0].target_id == 'decisions[0]'
    assert result.dispositions[0].cause == 'unsafe_optional_removal'


@pytest.mark.parametrize(('removed_field', 'retained_field', 'retained_value'), [
    ('rationale', 'alternatives_considered', 'Choose the lower cost option'),
    ('alternatives_considered', 'rationale', 'The lower cost option is preferred'),
])
def test_decision_optional_clear_cannot_leave_assertion_in_another_optional_field(
        removed_field, retained_field, retained_value):
    candidate = decision('Use PostgreSQL')
    candidate[removed_field] = 'cost'
    candidate[retained_field] = retained_value
    _, mandatory = setup([], 'Use PostgreSQL',
        {f'decisions[0].{removed_field}': {'status': 'unsupported', 'reason': None}},
        decisions=[candidate, decision('Use SQLite')])

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    assert result.eligible_target_ids == ('decisions[1]',)
    assert result.dispositions[0].cause == 'unsafe_optional_removal'
    assert result.dispositions[0].basis_claim_ids == (f'decisions[0].{removed_field}',)


def test_decision_simultaneous_optional_clearing_uses_complete_removal_plan():
    candidate = decision('Use PostgreSQL')
    candidate['rationale'] = 'cost'
    candidate['alternatives_considered'] = 'lower cost'
    _, mandatory = setup([], 'Use PostgreSQL', {
        'decisions[0].rationale': {'status': 'unsupported', 'reason': None},
        'decisions[0].alternatives_considered': {'status': 'uncertain', 'reason': 'insufficient_context'},
    }, decisions=[candidate])

    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)

    item, = result.decisions
    assert (item.rationale, item.alternatives_considered) == (None, None)
    assert item.review_reasons == ('evidence_unverified', 'claim_uncertain')


def test_unsupported_core_missing_condition_is_rejected_by_f_b1():
    _, mandatory = setup([action('conditional work'), action('other')], 'work', {'actions[0].task': {'status': 'unsupported', 'reason': None}})
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.eligible_target_ids == ('actions[1]',)
    assert result.dispositions[0].cause == 'mandatory_not_supported'


def test_raw_mismatch_with_direct_conflict_is_pending_later_gate():
    relation = {'kind': 'conflict', 'left_claim_id': 'actions[0].raw_due_expression', 'right_claim_id': 'actions[1].raw_due_expression'}
    _, mandatory = setup([dated('Friday'), dated('Thứ Sáu')], 'Thứ Sáu', relationships=[relation])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert state.eligible_target_ids == ('actions[0]', 'actions[1]')
    assert state.actions[0].pending_relationships == state.relationships
    assert state.actions[0].temporal is None
    assert state.actions[0].raw_due_expression == 'Friday'


def test_optional_conflict_with_surviving_content_rejects():
    candidate = action('work')
    candidate['owner'] = 'Nam'
    candidate['context'] = 'Responsibility rests with someone else'
    relation = {'kind': 'conflict', 'left_claim_id': 'actions[0].context', 'right_claim_id': 'actions[0].owner'}
    _, mandatory = setup([candidate, action('other')], 'work', {'actions[0].owner': {'status': 'unsupported', 'reason': None}}, [relation])
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.eligible_target_ids == ('actions[1]',)
    assert result.dispositions[0].cause == 'unsafe_optional_removal'


def test_uncertain_dependency_is_not_calendar_computed():
    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('must not resolve')
    _, mandatory = setup([dated('sau khi có dữ liệu')], 'sau khi có dữ liệu', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    result = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)
    assert result.actions[0].raw_due_expression == 'sau khi có dữ liệu'
    assert result.actions[0].temporal.resolution.status == 'unresolved'
    assert result.actions[0].temporal.resolution.source_segment_ids == ('seg-a1',)
    assert result.actions[0].temporal_review_reasons == ('temporal_unresolved', 'claim_uncertain')


def test_fc_d01_authorized_digest_matches_current_v15_resources():
    from app.prompts.registry import PromptRegistry
    from app.services.grouped_temporal import (
        _FC_D01_AUTHORIZED_BUNDLE_INTEGRITIES,
        _CONFLICTING_DEADLINES_BUNDLE_INTEGRITY,
        _FC_D01_BUNDLE_INTEGRITY,
    )

    bundle = PromptRegistry().get_grouped_evidence()
    assert _FC_D01_BUNDLE_INTEGRITY.hex() == '68a50ea81a6d9832a999f2fb59e6e1fe695b4687da800fb533337022b2bc355c'
    assert bundle._integrity == _CONFLICTING_DEADLINES_BUNDLE_INTEGRITY
    assert bundle._integrity in _FC_D01_AUTHORIZED_BUNDLE_INTEGRITIES


def test_supported_dependency_is_unresolved():
    _, mandatory = setup([dated('sau khi có dữ liệu')], 'sau khi có dữ liệu')
    result = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert result.actions[0].temporal.resolution.status == 'unresolved'
    assert result.actions[0].temporal_review_reasons == ('temporal_unresolved',)


def test_cleared_raw_also_removes_dependent_context():
    candidate = dated('Ngày 15')
    candidate['temporal_context_candidate'] = {'day': None, 'month': 12, 'year': 2026, 'source_segment_ids': ['seg-a1']}
    relation = {'kind': 'conflict', 'left_claim_id': 'actions[0].raw_due_expression', 'right_claim_id': 'actions[0].temporal_context'}
    _, mandatory = setup([candidate], 'Ngày 15', {'actions[0].raw_due_expression': {'status': 'unsupported', 'reason': None}}, [relation])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert state.eligible_target_ids == ('actions[0]',)
    assert state.actions[0].raw_due_expression is None
    assert state.actions[0].temporal is None


def test_uncertain_dependency_retains_bound_evidence_and_no_extra_calls():
    class Spy(TemporalResolver):
        def resolve(self, value):
            raise AssertionError('calendar resolution forbidden')
    candidate = dated('sau khi có dữ liệu')
    candidate['task'] = 'Nam cam kết hoàn thành báo cáo sau khi có dữ liệu.'
    provider, mandatory = setup([candidate], 'Nam cam kết hoàn thành báo cáo sau khi có dữ liệu.', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    state = GroupedPublicationSafeguardProcessor(resolver=Spy()).process(mandatory)
    item = state.actions[0]
    assert len(provider.calls) == 2
    assert item.raw_due_expression == 'sau khi có dữ liệu'
    assert (item.temporal.resolution.status, item.temporal.resolution.resolved_date,
            item.temporal.resolution.start_date, item.temporal.resolution.end_date,
            item.temporal.resolution.needs_review, item.temporal.resolution.source_segment_ids) == ('unresolved', None, None, None, True, ('seg-a1',))
    assert item.temporal_review_reasons == ('temporal_unresolved', 'claim_uncertain')
    assert 'owner_unconfirmed' in item.review_reasons
    assert item.temporal.context_source_ids == ()


@pytest.mark.parametrize('text,statuses', [
    ('different words', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}}),
    ('sau khi có dữ liệu', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'insufficient_context'}}),
    ('sau khi có dữ liệu', {'actions[0].raw_due_expression': {'status': 'unsupported', 'reason': 'dependency_only'}}),
])
def test_unapproved_dependency_does_not_create_unresolved(text, statuses):
    _, mandatory = setup([dated('sau khi có dữ liệu')], text, statuses)
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert state.actions[0].raw_due_expression is None
    assert state.actions[0].temporal is None


def test_stale_verifier_resource_does_not_authorize_dependency():
    from app.prompts.registry import PromptRegistry, GroupedEvidencePromptBundle, _evidence_digest
    class Stale(PromptRegistry):
        def get_grouped_evidence(self, prompt_version='evidence-v1.5'):
            bundle = super().get_grouped_evidence(prompt_version)
            system = bundle.system_template.replace('Remaining uncertainty must concern timing or temporal determination, not the dependency’s ownership, applicability or meaning.', 'Remaining uncertainty may concern applicability.')
            assert system != bundle.system_template
            return GroupedEvidencePromptBundle(bundle.prompt_version, system, bundle.verification_template,
                                                _evidence_digest(bundle.prompt_version, system, bundle.verification_template))
    provider = Scripted([dated('sau khi có dữ liệu')], {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model', registry=Stale())
    verified = asyncio.run(coordinator.run(request(['action_items'], 'sau khi có dữ liệu')))
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(GroupedMandatoryPublicationProcessor().process(verified))
    assert state.actions[0].raw_due_expression is None
    assert state.actions[0].temporal is None
    assert len(provider.calls) == 2


def test_negated_task_exhaustion_is_unverified():
    with pytest.raises(EvidenceVerificationFailure) as error:
        setup([action('cancelled work')], 'work', {'actions[0].task': {'status': 'unsupported', 'reason': 'negated'}})
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_mutated_dependency_review_contribution_is_internal():
    _, mandatory = setup([dated('sau khi có dữ liệu')], 'sau khi có dữ liệu', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    altered = replace(state.actions[0], temporal_review_reasons=('temporal_unresolved',))
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, actions=(altered,))
    assert error.value.code == 'INTERNAL_ERROR'


def test_uncertain_dependency_conflict_does_not_authorize_retention():
    relation = {'kind': 'conflict', 'left_claim_id': 'actions[0].raw_due_expression', 'right_claim_id': 'actions[1].raw_due_expression'}
    statuses = {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}}
    _, mandatory = setup([dated('sau khi có dữ liệu'), dated('Thứ Sáu')], 'sau khi có dữ liệu Thứ Sáu', statuses, [relation])
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert state.actions[0].raw_due_expression is None
    assert state.actions[0].temporal is None
    assert state.relationships == mandatory.verified.relationships


def test_retained_dependency_resolution_mutation_is_internal():
    _, mandatory = setup([dated('sau khi có dữ liệu')], 'sau khi có dữ liệu', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    altered_resolution = replace(state.actions[0].temporal.resolution, source_segment_ids=('seg-a2',))
    altered_temporal = replace(state.actions[0].temporal, resolution=altered_resolution)
    altered_action = replace(state.actions[0], temporal=altered_temporal)
    with pytest.raises(EvidenceVerificationFailure) as error:
        replace(state, actions=(altered_action,))
    assert error.value.code == 'INTERNAL_ERROR'


def test_uncertain_dependency_cannot_borrow_uncited_segment():
    candidate = dated('Hôm nay')
    _, mandatory = setup([candidate], 'không có cụm đó', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    state = GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert state.actions[0].raw_due_expression is None
    assert state.actions[0].temporal is None


def test_uncertain_dependency_unsafe_removal_exhausts_module():
    candidate = dated('sau khi có dữ liệu')
    candidate['task'] = 'Hoàn thành sau khi có dữ liệu'
    _, mandatory = setup([candidate], 'không có đoạn được trích dẫn', {'actions[0].raw_due_expression': {'status': 'uncertain', 'reason': 'dependency_only'}})
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationSafeguardProcessor(resolver=TemporalResolver()).process(mandatory)
    assert error.value.code == 'UNVERIFIED_EVIDENCE'


def test_resolver_cannot_mutate_verdict_during_safeguard_derivation():
    _, mandatory = setup([dated('Thứ Sáu')], 'Thứ Sáu')
    class MutatingResolver(TemporalResolver):
        def resolve(self, value):
            object.__setattr__(mandatory.verified.validated_output.verdicts[0], 'status', 'unsupported')
            return super().resolve(value)
    with pytest.raises(EvidenceVerificationFailure) as error:
        GroupedPublicationSafeguardProcessor(resolver=MutatingResolver()).process(mandatory)
    assert error.value.code == 'INTERNAL_ERROR'
