import asyncio
import json
from dataclasses import replace

import pytest

from app.core.config import Settings
from app.providers.models import ProviderResult, ProviderUsage
from app.services.factory import create_grouped_verification_orchestrator
from app.services.grouped_publication import GroupedMandatoryPublicationProcessor
from app.services.grouped_publication_models import ArtifactDisposition
from app.services.validation_models import EvidenceVerificationFailure
from test_grouped_execution import action, request
from test_grouped_verification import Provider


class PublicationProvider(Provider):
    def __init__(self, actions=None, topics=None, verdicts=None, decisions=None, issues=None):
        super().__init__()
        self.actions = actions
        self.topics = topics or []
        self.decisions = decisions
        self.issues = issues
        self.statuses = verdicts or {}

    async def generate(self, value):
        text = value.messages[1].content
        if text.startswith('Request context (untrusted JSON):'):
            result = await super().generate(value)
            payload = json.loads(result.content)
            for check in payload['checks']:
                if check['claim_id'] in self.statuses:
                    check['status'], check['reason'] = self.statuses[check['claim_id']]
            result.content = json.dumps(payload)
            return result
        self.calls.append(value)
        modules = json.loads(next(line for line in text.splitlines() if line.startswith('Requested modules: ')).split(': ', 1)[1])
        if 'action_items' in modules or 'decision_log' in modules or 'open_issues' in modules:
            decision = {'decision': 'Use PostgreSQL', 'rationale': None, 'alternatives_considered': None,
                        'source_segment_ids': ['seg-a1']}
            payload = {'decision_log': (self.decisions if self.decisions is not None else [decision]) if 'decision_log' in modules else None,
                       'open_issues': (self.issues if self.issues is not None else [issue('database timeout')]) if 'open_issues' in modules else None,
                       'action_items': (self.actions if self.actions is not None else [action('work')]) if 'action_items' in modules else None}
        else:
            payload = {'meeting_summary': {'overview': 'overview', 'source_segment_ids': ['seg-a1'], 'key_topics': self.topics}}
        return ProviderResult(content=json.dumps(payload), model_id='model', finish_reason='stop', usage=ProviderUsage(input_tokens=0, output_tokens=2))


def run(modules, **kwargs):
    provider = PublicationProvider(**kwargs)
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    verified = asyncio.run(coordinator.run(request(modules)))
    return provider, verified


def topic(name, source='seg-a1'):
    return {'topic': name, 'brief_discussion': name, 'source_segment_ids': [source]}


def decision(name, source='seg-a1'):
    return {'decision': name, 'rationale': None, 'alternatives_considered': None,
            'source_segment_ids': [source]}


def issue(name, source='seg-a1'):
    return {'issue_or_question': name, 'raised_by': None, 'blocker_severity': None,
            'source_segment_ids': [source]}


@pytest.mark.parametrize('modules,count,expected', [(['action_items'], 2, ('actions[0]',)), (['meeting_summary'], 2, ('summary',)), (['action_items', 'meeting_summary'], 3, ('summary', 'actions[0]'))])
def test_publication_preserves_execution_and_adds_no_calls(modules, count, expected):
    provider, verified = run(modules)
    metadata, usage = verified.stage_metadata, verified.token_usage
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == expected
    assert result.dispositions == ()
    assert result.verified_empty_actions is False
    assert result.verified is verified
    assert verified.stage_metadata == metadata and verified.token_usage == usage
    assert len(provider.calls) == count
    result.validate()


@pytest.mark.parametrize('status', ['uncertain', 'unsupported'])
def test_summary_overview_failure_is_terminal(status):
    _, verified = run(['meeting_summary', 'action_items'], verdicts={'summary.overview': (status, None)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_topics_account_for_original_indexes():
    _, verified = run(['meeting_summary'], topics=[topic('bad source', 'missing'), topic('bad'), topic('uncertain'), topic('ok')], verdicts={'summary.key_topics[1]': ('unsupported', None), 'summary.key_topics[2]': ('uncertain', None)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('summary', 'summary.key_topics[3]')
    assert result.dispositions == (ArtifactDisposition('summary.key_topics[0]', 'source_invalid', 'invalid_source_reference', (), None), ArtifactDisposition('summary.key_topics[1]', 'rejected', 'mandatory_not_supported', ('summary.key_topics[1]',), None), ArtifactDisposition('summary.key_topics[2]', 'rejected', 'mandatory_not_supported', ('summary.key_topics[2]',), None))


@pytest.mark.parametrize('reason,kind', [('not_qualified','lifecycle_excluded'), ('cancelled','lifecycle_excluded'), ('completed','lifecycle_excluded'), ('superseded','lifecycle_excluded'), ('negated','rejected'), ('conditional_only','rejected'), (None,'rejected')])
def test_action_classification(reason, kind):
    _, verified = run(['action_items'], actions=[action('excluded'), action('kept')], verdicts={'actions[0].task': ('unsupported', reason)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    cause = 'business_lifecycle_exclusion' if kind == 'lifecycle_excluded' else 'mandatory_not_supported'
    assert result.dispositions == (ArtifactDisposition('actions[0]', kind, cause, ('actions[0].task',), None),)
    assert result.eligible_target_ids == ('actions[1]',)
    assert verified.verdicts[0].reason == reason


@pytest.mark.parametrize('status', ['uncertain', 'unsupported'])
def test_original_empty_actions_requires_supported_absence(status):
    _, verified = run(['action_items'], actions=[], verdicts={'actions.absence': (status, None)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_original_empty_actions_preserves_distinct_state():
    _, verified = run(['action_items'], actions=[])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.verified_empty_actions is True
    assert result.eligible_target_ids == result.dispositions == ()


@pytest.mark.parametrize('status,reason', [
    ('uncertain', None), ('uncertain', 'insufficient_context'),
    ('uncertain', 'conflicting_statements'), ('unsupported', None),
    ('unsupported', 'cancelled'),
])
def test_nonempty_actions_cannot_become_empty(status, reason):
    _, verified = run(['action_items'], verdicts={'actions[0].task': (status, reason)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


@pytest.mark.parametrize('status,reason,kind,basis', [
    ('unsupported', 'superseded', 'lifecycle_excluded', 'decisions[0].active_state'),
    ('unsupported', 'not_qualified', 'lifecycle_excluded', 'decisions[0].active_state'),
    ('uncertain', None, 'rejected', 'decisions[0].active_state'),
    ('unsupported', 'conditional_only', 'rejected', 'decisions[0].active_state'),
])
def test_decision_active_state_classification(status, reason, kind, basis):
    _, verified = run(['decision_log'], decisions=[decision('old'), decision('current')],
                      verdicts={'decisions[0].active_state': (status, reason)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('decisions[1]',)
    assert result.dispositions == (ArtifactDisposition('decisions[0]', kind,
        'business_lifecycle_exclusion' if kind == 'lifecycle_excluded' else 'mandatory_not_supported',
        (basis,), None),)


def test_decision_disposition_target_is_a_valid_artifact_identity():
    disposition = ArtifactDisposition('decisions[12]', 'rejected', 'mandatory_not_supported',
                                      ('decisions[12].active_state',), None)
    assert disposition.target_id == 'decisions[12]'


def test_decision_core_failure_takes_precedence_over_supersession():
    _, verified = run(['decision_log'], verdicts={
        'decisions[0].decision': ('unsupported', 'negated'),
        'decisions[0].active_state': ('unsupported', 'superseded'),
        'decisions[1].decision': ('supported', None),
        'decisions[1].active_state': ('supported', None),
    }, decisions=[decision('hallucinated'), decision('current')])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.dispositions == (ArtifactDisposition('decisions[0]', 'rejected',
        'mandatory_not_supported', ('decisions[0].decision',), None),)


@pytest.mark.parametrize('status', ['uncertain', 'unsupported'])
def test_original_empty_decisions_requires_supported_absence(status):
    _, verified = run(['decision_log'], decisions=[], verdicts={'decisions.absence': (status, None)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_original_empty_decisions_preserves_distinct_state():
    _, verified = run(['decision_log'], decisions=[])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.verified_empty_decisions is True
    assert result.eligible_target_ids == result.dispositions == ()


def test_nonempty_decisions_cannot_become_empty():
    _, verified = run(['decision_log'], verdicts={'decisions[0].decision': ('unsupported', 'negated')})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_issue_core_and_unresolved_state_are_mandatory_with_exact_lifecycle_basis():
    _, verified = run(['open_issues'], issues=[issue('resolved issue'), issue('database timeout')], verdicts={
        'issues[0].unresolved_state': ('unsupported', 'resolved')})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('issues[1]',)
    assert result.dispositions == (ArtifactDisposition('issues[0]', 'lifecycle_excluded',
        'business_lifecycle_exclusion', ('issues[0].unresolved_state',), None),)
    assert result.verified_empty_issues is False


def test_issue_core_failure_takes_precedence_over_lifecycle_reason():
    _, verified = run(['open_issues'], issues=[issue('unsupported question'), issue('database timeout')], verdicts={
        'issues[0].issue_or_question': ('unsupported', 'negated'),
        'issues[0].unresolved_state': ('unsupported', 'resolved')})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.dispositions == (ArtifactDisposition('issues[0]', 'rejected',
        'mandatory_not_supported', ('issues[0].issue_or_question',), None),)


@pytest.mark.parametrize('status', ['uncertain', 'unsupported'])
def test_original_empty_issues_requires_supported_absence(status):
    _, verified = run(['open_issues'], issues=[], verdicts={'issues.absence': (status, None)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_original_empty_issues_preserves_distinct_state():
    _, verified = run(['open_issues'], issues=[])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.verified_empty_issues is True
    assert result.eligible_target_ids == result.dispositions == ()


def test_group_a_mixed_publication_tracks_empty_and_populated_modules():
    _, verified = run(['action_items', 'decision_log', 'open_issues'], actions=[],
                      decisions=[decision('Use PostgreSQL')], issues=[])

    result = GroupedMandatoryPublicationProcessor().process(verified)

    assert result.eligible_target_ids == ('decisions[0]',)
    assert (result.verified_empty_actions, result.verified_empty_decisions,
            result.verified_empty_issues) == (True, False, True)
    assert result.dispositions == ()


@pytest.mark.parametrize('unrequested', ['action_items', 'decision_log', 'open_issues'])
def test_unrequested_group_a_module_has_no_absence_claim_or_artifact_target(unrequested):
    modules = [module for module in ('action_items', 'decision_log', 'open_issues') if module != unrequested]
    _, verified = run(modules)
    aggregate = verified.extraction.source_validated
    absence_target = {'action_items': 'actions', 'decision_log': 'decisions', 'open_issues': 'issues'}[unrequested]

    assert f'{absence_target}.absence' not in {claim.claim_id for claim in aggregate.claims}
    assert not any(target == absence_target or target.startswith(f'{absence_target}[')
                   for target in aggregate.original_targets)
    GroupedMandatoryPublicationProcessor().process(verified).validate()


@pytest.mark.parametrize('reason', ['resolved', 'not_qualified'])
def test_nonempty_issue_list_cannot_become_empty_by_lifecycle_exclusion(reason):
    _, verified = run(['open_issues'], verdicts={'issues[0].unresolved_state': ('unsupported', reason)})
    with pytest.raises(EvidenceVerificationFailure) as exc:
        GroupedMandatoryPublicationProcessor().process(verified)
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'


def test_mixed_actions_and_mutated_intermediate():
    _, verified = run(['action_items'], actions=[action('kept'), action('invalid','missing'), action('rejected'), action('cancelled')], verdicts={'actions[2].task': ('uncertain', None), 'actions[3].task': ('unsupported', 'cancelled')})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('actions[0]',)
    assert result.dispositions == (ArtifactDisposition('actions[1]', 'source_invalid', 'invalid_source_reference', (), None), ArtifactDisposition('actions[2]', 'rejected', 'mandatory_not_supported', ('actions[2].task',), None), ArtifactDisposition('actions[3]', 'lifecycle_excluded', 'business_lifecycle_exclusion', ('actions[3].task',), None))
    with pytest.raises(EvidenceVerificationFailure) as exc:
        replace(result, eligible_target_ids=('actions[0]', 'actions[1]'))
    assert exc.value.code == 'INTERNAL_ERROR'


def test_supported_overview_without_eligible_topics():
    _, verified = run(['meeting_summary'], topics=[topic('bad')], verdicts={'summary.key_topics[0]': ('unsupported', None)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('summary',)
    assert result.dispositions == (ArtifactDisposition('summary.key_topics[0]', 'rejected', 'mandatory_not_supported', ('summary.key_topics[0]',), None),)
    assert result.verified_empty_actions is False


def test_supported_task_with_unconfirmed_owner_continues():
    candidate = action('work')
    candidate['owner'] = 'someone'
    _, verified = run(['action_items'], actions=[candidate], verdicts={'actions[0].owner': ('uncertain', None)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    assert result.eligible_target_ids == ('actions[0]',)
    assert verified.verdicts[1].status == 'uncertain'


@pytest.mark.parametrize('replacement', [(), ('actions[0]', 'actions[0]'), ('actions[42]',)])
def test_invalid_accounting_is_internal(replacement):
    _, verified = run(['action_items'])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    with pytest.raises(EvidenceVerificationFailure) as exc:
        replace(result, eligible_target_ids=replacement)
    assert exc.value.code == 'INTERNAL_ERROR'


def test_wrong_input_and_cross_attempt_are_internal():
    processor = GroupedMandatoryPublicationProcessor()
    with pytest.raises(EvidenceVerificationFailure) as exc:
        processor.process(object())
    assert exc.value.code == 'INTERNAL_ERROR'
    _, first = run(['action_items'])
    _, second = run(['action_items'])
    result = processor.process(first)
    with pytest.raises(EvidenceVerificationFailure) as exc:
        replace(result, verified=second)
    assert exc.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('what', ['verdict', 'metadata'])
def test_nested_mutation_is_internal_and_does_not_leak(what):
    _, verified = run(['action_items'])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    if what == 'verdict':
        object.__setattr__(verified.validated_output.verdicts[0], 'status', 'private sentinel')
    else:
        object.__setattr__(verified.verification_metadata.token_usage, 'input_tokens', 777)
    with pytest.raises(EvidenceVerificationFailure) as exc:
        result.validate()
    assert exc.value.code == 'INTERNAL_ERROR'
    assert 'private sentinel' not in str(exc.value)


def test_verified_state_cannot_build_public_response():
    from app.services.response_builder import ResponseBuilder
    from app.services.validation_models import ResponseConstructionFailure
    _, verified = run(['action_items'])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    with pytest.raises(ResponseConstructionFailure):
        ResponseBuilder().build(result)


def test_all_source_invalid_actions_fail_before_verification():
    from app.core.errors import ExtractionServiceError
    provider = PublicationProvider(actions=[action('bad', 'missing')])
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    with pytest.raises(ExtractionServiceError) as exc:
        asyncio.run(coordinator.run(request(['action_items'])))
    assert exc.value.code == 'UNVERIFIED_EVIDENCE'
    assert len(provider.calls) == 1


def test_relationship_mutation_is_internal():
    _, verified = run(['action_items'])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    object.__setattr__(verified.validated_output, 'relationships', ('private sentinel',))
    with pytest.raises(EvidenceVerificationFailure) as exc:
        result.validate()
    assert exc.value.code == 'INTERNAL_ERROR'
    assert 'private sentinel' not in str(exc.value)


@pytest.mark.parametrize('changed', ['request', 'revision'])
def test_cross_request_or_revision_substitution_is_internal(changed):
    _, verified = run(['action_items'])
    result = GroupedMandatoryPublicationProcessor().process(verified)
    provider = PublicationProvider()
    coordinator = create_grouped_verification_orchestrator(Settings(openrouter_model='model'), provider=provider, provider_name='fake', model_id='model')
    req = request(['action_items'], revision='other-revision' if changed == 'revision' else None)
    if changed == 'request':
        req.request_id = 'other-request'
    other = asyncio.run(coordinator.run(req))
    with pytest.raises(EvidenceVerificationFailure) as exc:
        replace(result, verified=other)
    assert exc.value.code == 'INTERNAL_ERROR'


@pytest.mark.parametrize('replacement', [
    (ArtifactDisposition('actions[0]', 'rejected', 'mandatory_not_supported', ('actions[1].task',), None),),
    (ArtifactDisposition('actions[1]', 'rejected', 'mandatory_not_supported', ('actions[1].task',), None),),
    (),
])
def test_substituted_disposition_or_basis_is_internal(replacement):
    _, verified = run(['action_items'], actions=[action('bad'), action('good')], verdicts={'actions[0].task': ('unsupported', None)})
    result = GroupedMandatoryPublicationProcessor().process(verified)
    with pytest.raises(EvidenceVerificationFailure) as exc:
        replace(result, dispositions=replacement)
    assert exc.value.code == 'INTERNAL_ERROR'


def test_grouped_temporal_eligibility_binds_real_v15_verdict():
    from datetime import date
    from app.services.grouped_temporal import grouped_temporal_eligible
    candidate = action('work')
    candidate['raw_due_expression'] = '2026-12-15'
    candidate['temporal_source_segment_ids'] = ['seg-a1']
    _, verified = run(['action_items'], actions=[candidate])
    mandatory = GroupedMandatoryPublicationProcessor().process(verified)
    assert grouped_temporal_eligible(mandatory, 'actions[0]', anchor_date=verified.extraction.plan.request.meeting.anchor_date)
    with pytest.raises(ValueError):
        grouped_temporal_eligible(mandatory, 'actions[1]', anchor_date=date(2026, 12, 7))
