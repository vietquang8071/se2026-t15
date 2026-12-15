"""Deterministic mandatory gates; eligible targets still require later safeguards."""
from hashlib import sha256
import pickle

from app.services.grouped_evidence import GroupedEvidenceVerifiedExtraction, EvaluationVerified
from app.services.grouped_publication_models import ArtifactDisposition, GroupedMandatoryValidatedExtraction
from app.services.pipeline_profile import FOUR_MODULE_PROFILE, PipelineProfile
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure


def _integrity(verified, eligible, dispositions, empty_actions, empty_decisions, empty_issues):
    return sha256(pickle.dumps((verified, eligible, dispositions, empty_actions, empty_decisions, empty_issues), protocol=5)).digest()


def _derive(verified):
    if type(verified) not in (GroupedEvidenceVerifiedExtraction, EvaluationVerified):
        raise ValueError()
    verified.validate()
    extraction = verified.extraction
    source = extraction.source_validated
    plan = source.plan
    if type(plan.profile) is not PipelineProfile or plan.profile != FOUR_MODULE_PROFILE:
        raise ValueError()
    source.validate()
    original = source.original_candidate
    source.source_valid_candidate
    targets = source.original_targets
    all_verdicts = verified.validated_output.verdicts
    verdicts = {item.claim.claim_id: item for item in all_verdicts}
    if len(verdicts) != len(all_verdicts) or len(set(targets)) != len(targets):
        raise ValueError()
    invalid = {d.target_id: d for d in source.dispositions}
    if len(invalid) != len(source.dispositions) or not set(invalid).issubset(targets):
        raise ValueError()
    eligible, decided = [], []
    for target in targets:
        if target in invalid:
            decided.append(ArtifactDisposition(target, 'source_invalid', 'invalid_source_reference', (), None))
            continue
        if target.startswith('decisions['):
            claim_ids = (f'{target}.decision', f'{target}.active_state')
            core, active = (verdicts[claim_id] for claim_id in claim_ids)
            if any(verdict.claim.target_id != target for verdict in (core, active)):
                raise ValueError()
            if core.status == 'supported' and active.status == 'supported':
                eligible.append(target)
                continue
            if core.status == 'supported' and active.status == 'unsupported' and active.reason in {'superseded', 'not_qualified'}:
                decided.append(ArtifactDisposition(target, 'lifecycle_excluded', 'business_lifecycle_exclusion',
                                                   (claim_ids[1],), None))
            else:
                failed = claim_ids[0] if core.status != 'supported' else claim_ids[1]
                decided.append(ArtifactDisposition(target, 'rejected', 'mandatory_not_supported', (failed,), None))
            continue
        if target.startswith('issues['):
            claim_ids = (f'{target}.issue_or_question', f'{target}.unresolved_state')
            core, lifecycle = (verdicts[claim_id] for claim_id in claim_ids)
            if any(verdict.claim.target_id != target for verdict in (core, lifecycle)):
                raise ValueError()
            if core.status == 'supported' and lifecycle.status == 'supported':
                eligible.append(target)
            elif (core.status == 'supported' and lifecycle.status == 'unsupported'
                  and lifecycle.reason in {'resolved', 'not_qualified'}):
                decided.append(ArtifactDisposition(target, 'lifecycle_excluded', 'business_lifecycle_exclusion',
                                                   (claim_ids[1],), None))
            else:
                failed = claim_ids[0] if core.status != 'supported' else claim_ids[1]
                decided.append(ArtifactDisposition(target, 'rejected', 'mandatory_not_supported', (failed,), None))
            continue
        claim_id = 'summary.overview' if target == 'summary' else f'{target}.task' if target.startswith('actions[') else target
        verdict = verdicts[claim_id]
        if verdict.claim.target_id != target:
            raise ValueError()
        if verdict.status == 'supported':
            eligible.append(target)
        elif target == 'summary':
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
        else:
            lifecycle = (target.startswith('actions[') and verdict.status == 'unsupported'
                         and verdict.reason in {'not_qualified', 'cancelled', 'completed', 'superseded'})
            kind = 'lifecycle_excluded' if lifecycle else 'rejected'
            cause = 'business_lifecycle_exclusion' if lifecycle else 'mandatory_not_supported'
            decided.append(ArtifactDisposition(target, kind, cause, (claim_id,), None))
    empty = original.action_items is not None and not original.action_items
    if empty:
        if verdicts['actions.absence'].status != 'supported':
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.',
                                              diagnostic_category='strict_absence_failed')
    elif original.action_items is not None and not any(t.startswith('actions[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    empty_decisions = original.decision_log is not None and not original.decision_log
    if empty_decisions:
        if verdicts['decisions.absence'].status != 'supported':
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.',
                                              diagnostic_category='strict_absence_failed')
    elif original.decision_log is not None and not any(t.startswith('decisions[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    empty_issues = original.open_issues is not None and not original.open_issues
    if empty_issues:
        if verdicts['issues.absence'].status != 'supported':
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.',
                                              diagnostic_category='strict_absence_failed')
    elif original.open_issues is not None and not any(t.startswith('issues[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    return tuple(eligible), tuple(decided), empty, empty_decisions, empty_issues


class GroupedMandatoryPublicationProcessor:
    def process(self, verified: GroupedEvidenceVerifiedExtraction) -> GroupedMandatoryValidatedExtraction:
        try:
            decisions = _derive(verified)
            return GroupedMandatoryValidatedExtraction(verified, *decisions, _integrity(verified, *decisions))
        except EvidenceVerificationFailure as exc:
            if exc.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped verified state.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped verified state.') from None


from app.services.grouped_final_publication import (
    GroupedValidatedExtraction, _check_resolver, _digest, _pipeline,
)


class GroupedPublicationProcessor:
    def __init__(self, *, resolver: TemporalResolver):
        self._resolver = resolver

    def process(self, verified: GroupedEvidenceVerifiedExtraction) -> GroupedValidatedExtraction:
        return self._process(verified, diagnostics=None)

    def process_with_diagnostics(self, verified: GroupedEvidenceVerifiedExtraction, diagnostics) -> GroupedValidatedExtraction:
        return self._process(verified, diagnostics=diagnostics)

    def _process(self, verified, diagnostics):
        try:
            _check_resolver(self._resolver)
            selected, values = _pipeline(verified, self._resolver, diagnostics=diagnostics)
            result = GroupedValidatedExtraction(verified, selected, *values, self._resolver, id(self._resolver),
                                                _digest(verified, selected, values, id(self._resolver)))
            if diagnostics is not None:
                try:
                    diagnostics.record_publication_stage('validated', result)
                except Exception:
                    pass
            return result
        except EvidenceVerificationFailure as error:
            if error.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped publication input.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped publication input.') from None
