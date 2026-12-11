"""Deterministic mandatory gates; eligible targets still require later safeguards."""
from hashlib import sha256
import pickle

from app.services.grouped_evidence import GroupedEvidenceVerifiedExtraction
from app.services.grouped_publication_models import ArtifactDisposition, GroupedMandatoryValidatedExtraction
from app.services.pipeline_profile import FOUR_MODULE_PROFILE, PipelineProfile
from app.services.temporal_resolver import TemporalResolver
from app.services.validation_models import EvidenceVerificationFailure


def _integrity(verified, eligible, dispositions, empty):
    return sha256(pickle.dumps((verified, eligible, dispositions, empty), protocol=5)).digest()


def _derive(verified):
    if type(verified) is not GroupedEvidenceVerifiedExtraction:
        raise ValueError()
    verified.validate()
    extraction = verified.extraction
    source = extraction.source_validated
    plan = extraction.plan
    if type(plan.profile) is not PipelineProfile or plan.profile != FOUR_MODULE_PROFILE:
        raise ValueError()
    source.validate()
    original = source.original_candidate
    source.source_valid_candidate
    targets = source.original_targets
    all_verdicts = verified.verdicts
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
            raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    elif original.action_items is not None and not any(t.startswith('actions[') for t in eligible):
        raise EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'Mandatory evidence was not verified.')
    return tuple(eligible), tuple(decided), empty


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
        try:
            _check_resolver(self._resolver)
            selected, values = _pipeline(verified, self._resolver)
            return GroupedValidatedExtraction(verified, selected, *values, self._resolver, id(self._resolver),
                                              _digest(verified, selected, values, id(self._resolver)))
        except EvidenceVerificationFailure as error:
            if error.code == 'UNVERIFIED_EVIDENCE':
                raise
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped publication input.') from None
        except Exception:
            raise EvidenceVerificationFailure('INTERNAL_ERROR', 'Invalid grouped publication input.') from None
