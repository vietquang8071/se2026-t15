"""Request-bound V15 prompt preparation; no provider invocation."""
import json
from dataclasses import dataclass, field
from hashlib import sha256
from string import Template

from app.prompts.registry import GroupedEvidencePromptBundle, PromptRegistryError, validate_grouped_evidence_bundle
from app.prompts.renderer import PromptRenderer, PromptRendererError
from app.providers.models import ProviderMessage, ProviderRequest
from app.schemas.candidates import _raw_candidate_data
from app.services.grouped_execution_models import GroupedExecutionResult, EvaluationOrigin
from app.services.pipeline_profile import GROUPED_PROFILES


def project_grouped_evidence(extraction: GroupedExecutionResult) -> tuple[dict, list]:
    """Project source-valid artifacts once per target and canonical claims."""
    try:
        if type(extraction) not in (GroupedExecutionResult, EvaluationOrigin):
            raise ValueError()
        extraction.validate()
        if extraction.plan.profile not in GROUPED_PROFILES:
            raise ValueError()
        state = extraction.source_validated
        contexts = {}
        if state.group_b is not None:
            group = state.group_b
            summary = group.source_valid_candidate.meeting_summary
            contexts['summary'] = {'overview': summary.overview, 'source_segment_ids': list(summary.source_segment_ids)}
            for index, topic in zip(group.topic_indexes, summary.key_topics, strict=True):
                contexts[f'summary.key_topics[{index}]'] = topic.model_dump(mode='json')
        if state.action_group is not None:
            group = state.action_group
            actions = group.source_valid_candidate.action_items
            if group.original_candidate.action_items is not None and not group.original_candidate.action_items:
                contexts['actions'] = {'module': 'action_items'}
            if actions is not None:
                for index, action in zip(group.action_indexes, actions, strict=True):
                    contexts[f'actions[{index}]'] = action.model_dump(mode='json')
        if state.group_a is not None:
            group = state.group_a
            decisions = group.source_valid_candidate.decision_log
            if group.original_candidate.decision_log is not None and not group.original_candidate.decision_log:
                contexts['decisions'] = {'module': 'decision_log'}
            if decisions is not None:
                for index, decision in zip(group.decision_indexes, decisions, strict=True):
                    contexts[f'decisions[{index}]'] = decision.model_dump(mode='json')
            issues = group.source_valid_candidate.open_issues
            if group.original_candidate.open_issues is not None and not group.original_candidate.open_issues:
                contexts['issues'] = {'module': 'open_issues'}
            if issues is not None:
                for index, issue in zip(group.issue_indexes, issues, strict=True):
                    contexts[f'issues[{index}]'] = issue.model_dump(mode='json')
        claims = [{'claim_id': c.claim_id, 'target_id': c.target_id, 'claim_type': c.claim_type,
                   'content': c.content, 'source_segment_ids': list(c.source_segment_ids)} for c in state.claims]
        if set(contexts) != {claim['target_id'] for claim in claims}:
            raise ValueError()
        return contexts, claims
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        raise PromptRendererError('Grouped evidence context is invalid.') from None


def _make_request(extraction, bundle, budget):
    try:
        if type(extraction) not in (GroupedExecutionResult, EvaluationOrigin) or type(bundle) is not GroupedEvidencePromptBundle:
            raise ValueError()
        extraction.validate()
        validate_grouped_evidence_bundle(bundle)
        if extraction.plan.profile not in GROUPED_PROFILES or type(budget) is not int or budget <= 0:
            raise ValueError()
        contexts, claims = project_grouped_evidence(extraction)
        request = extraction.plan.request
        values = {
            'request_context_json': {'request_id': request.request_id, 'meeting_id': request.meeting.id,
                'transcript_revision_id': request.transcript.revision_id, 'anchor_date': request.meeting.anchor_date.isoformat(),
                'timezone': request.meeting.timezone, 'requested_modules': list(request.extraction.requested_modules)},
            'participant_mapping_json': [{'participant_id': p.id, 'display_name': p.display_name, 'speaker_ids': list(p.speaker_ids)} for p in request.meeting.participants],
            'transcript_segments_json': PromptRenderer._transcript_segments(request),
            'artifact_contexts_json': contexts,
            'claims_json': claims,
        }
        user = Template(bundle.verification_template).substitute({k: json.dumps(v, ensure_ascii=False, allow_nan=False) for k, v in values.items()})
        return ProviderRequest(messages=[ProviderMessage(role='system', content=bundle.system_template), ProviderMessage(role='user', content=user)],
                               structured_output_mode='json_object', temperature=0, max_output_tokens=budget)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, PromptRegistryError):
        raise PromptRendererError('Grouped evidence prompt could not be rendered.') from None


def _binding(extraction, bundle, budget, request):
    context = extraction.executed_groups[0].metadata.context
    records = tuple((g.metadata.association_binding, g.metadata.provider, g.metadata.requested_model_id,
                     g.metadata.returned_model_id, g.metadata.effective_settings) for g in extraction.executed_groups)
    data = (context.execution_id, extraction.source_validated._binding, records, bundle._integrity, budget, _raw_candidate_data(request))
    return sha256(repr(data).encode('utf-8')).digest()


@dataclass(frozen=True, slots=True)
class RenderedGroupedEvidencePrompt:
    extraction: GroupedExecutionResult = field(repr=False)
    bundle: GroupedEvidencePromptBundle = field(repr=False)
    provider_request: ProviderRequest = field(repr=False)
    max_output_tokens: int
    _integrity: bytes = field(repr=False)
    prompt_version: str = 'evidence-v1.5'

    def __post_init__(self):
        self.validate()

    def validate(self):
        try:
            if (type(self.extraction) is not GroupedExecutionResult or type(self.bundle) is not GroupedEvidencePromptBundle
                    or type(self.provider_request) is not ProviderRequest or type(self._integrity) is not bytes
                    or type(self.prompt_version) is not str or self.prompt_version != 'evidence-v1.5'
                    or type(self.provider_request.messages) is not list
                    or type(self.provider_request.max_output_tokens) is not int
                    or type(self.provider_request.temperature) not in (int, float)
                    or type(self.provider_request.structured_output_mode) is not str
                    or any(type(message) is not ProviderMessage or type(message.role) is not str
                           or type(message.content) is not str for message in self.provider_request.messages)):
                raise ValueError()
            expected = _make_request(self.extraction, self.bundle, self.max_output_tokens)
            actual_data = _raw_candidate_data(self.provider_request)
            if actual_data != _raw_candidate_data(expected) or self._integrity != _binding(self.extraction, self.bundle, self.max_output_tokens, expected):
                raise ValueError()
            ProviderRequest.model_validate(actual_data)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError, PromptRegistryError):
            raise PromptRendererError('Invalid grouped evidence render state.') from None


class GroupedEvidenceRenderer:
    def __init__(self, settings, *, budget=None):
        if budget is None:
            budget = settings.openrouter_verifier_max_output_tokens
        if type(budget) is not int or budget <= 0:
            raise PromptRendererError('Invalid verifier budget.')
        self._budget = budget

    def render(self, extraction: GroupedExecutionResult, bundle: GroupedEvidencePromptBundle) -> RenderedGroupedEvidencePrompt:
        request = _make_request(extraction, bundle, self._budget)
        try:
            return RenderedGroupedEvidencePrompt(extraction, bundle, request, self._budget, _binding(extraction, bundle, self._budget, request))
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
            raise PromptRendererError('Grouped evidence prompt could not be rendered.') from None
