"""Provider-neutral rendering of unverified grouped extraction input."""

from dataclasses import dataclass
from string import Template

from pydantic import Field, field_validator

from app.core.config import Settings
from app.prompts.registry import GroupedPromptBundle, PromptRegistryError
from app.prompts.renderer import PromptRenderer, PromptRendererError
from app.providers.models import ProviderMessage, ProviderRequest
from app.schemas.common import ContractModel, NonBlankString, OpaqueId, ensure_unique
from app.services.grouped_planning import GroupedExtractionPlan, HYBRID_PROFILE, grouped_stage_budgets
from app.schemas.candidates import SUMMARY_STAGES
from app.services.grouped_source_validation import SourceValidatedGroup


class _Hint(ContractModel):
    source_segment_ids: list[OpaqueId] = Field(min_length=1)

    @field_validator('source_segment_ids')
    @classmethod
    def unique_sources(cls, value: list[str]) -> list[str]:
        ensure_unique(value, label='source_segment_ids')
        return value


class DecisionHint(_Hint):
    decision: NonBlankString


class OpenIssueHint(_Hint):
    issue_or_question: NonBlankString


class ActionHint(_Hint):
    task: NonBlankString
    owner: NonBlankString | None
    raw_due_expression: NonBlankString | None


class GroupAHints(ContractModel):
    decisions: list[DecisionHint] | None
    open_issues: list[OpenIssueHint] | None
    actions: list[ActionHint] | None


def project_group_a_hints(plan: GroupedExtractionPlan, group_a: SourceValidatedGroup) -> GroupAHints:
    """Project only source-valid Group A data bound to this complete plan."""
    try:
        plan.validate()
        if type(group_a) is not SourceValidatedGroup:
            raise ValueError('Invalid group.')
        group_a.validate()
        stages = dict(plan.stages)
        if (set(stages) != {'group_a', 'group_b'} or group_a.stage != 'group_a'
                or group_a.mask != stages['group_a'] or group_a.plan != plan
                or group_a.plan._request_json != plan._request_json
                or group_a.plan.bundles != plan.bundles):
            raise ValueError('Incompatible group.')
        candidate = group_a.source_valid_candidate
        return _project(candidate)
    except (ValueError, TypeError, AttributeError, KeyError):
        raise ValueError('Invalid grouped hint source.') from None


def _project(candidate) -> GroupAHints:
    return GroupAHints(
        decisions=None if candidate.decision_log is None else [
            DecisionHint(decision=item.decision, source_segment_ids=list(item.source_segment_ids))
            for item in candidate.decision_log
        ],
        open_issues=None if candidate.open_issues is None else [
            OpenIssueHint(issue_or_question=item.issue_or_question,
                          source_segment_ids=list(item.source_segment_ids))
            for item in candidate.open_issues
        ],
        actions=None if candidate.action_items is None else [
            ActionHint(task=item.task, owner=item.owner,
                       raw_due_expression=item.raw_due_expression,
                       source_segment_ids=list(item.source_segment_ids))
            for item in candidate.action_items
        ],
    )


def _hybrid_hints(plan, stage, preceding):
    expected = tuple(name for name, _ in plan.stages if name not in SUMMARY_STAGES) if stage in SUMMARY_STAGES else ()
    if type(preceding) is not tuple or len(preceding) != len(expected):
        raise ValueError('Unexpected Hybrid hint sources.')
    if not preceding:
        return None
    hints = dict(decisions=None, open_issues=None, actions=None)
    for name, group in zip(expected, preceding, strict=True):
        if type(group) is not SourceValidatedGroup or group.plan != plan or group.stage != name:
            raise ValueError('Incompatible Hybrid hint source.')
        group.validate()
        for key, items in _project(group.source_valid_candidate).model_dump().items():
            if items is not None:
                if key == 'actions':
                    # Dates embedded in task text are also unverified; the transcript governs.
                    for item in items:
                        del item['raw_due_expression']
                hints[key] = items
    return hints


@dataclass(frozen=True, slots=True)
class RenderedGroupedPrompt:
    stage: str
    modules: tuple[str, ...]
    prompt_version: str
    candidate_schema_version: str
    provider_request: ProviderRequest


class GroupedPromptRenderer:
    def __init__(self, settings: Settings) -> None:
        self._budgets = grouped_stage_budgets(settings, HYBRID_PROFILE) | {
            'group_a': settings.openrouter_group_a_max_output_tokens,
            'group_b': settings.openrouter_group_b_max_output_tokens,
        }

    def render(self, plan: GroupedExtractionPlan, bundle: GroupedPromptBundle, *, group_a: SourceValidatedGroup | None = None, preceding: tuple = ()) -> RenderedGroupedPrompt:
        try:
            plan.validate()
            stages = dict(plan.stages)
            stage = bundle.stage
            mask = stages[stage]
            if bundle.prompt_version != plan.profile.extraction or bundle.candidate_schema_version != plan.profile.candidate or tuple(name for name, _ in bundle.module_templates) != mask:
                raise ValueError('Incompatible bundle.')
            if bundle != plan.bundles[list(stages).index(stage)]:
                raise ValueError('Incompatible prompt resources.')
            if plan.profile == HYBRID_PROFILE:
                if group_a is not None:
                    raise ValueError('Unexpected historical hints.')
                hint_data = _hybrid_hints(plan, stage, preceding)
            elif preceding:
                raise ValueError('Unexpected Hybrid hints.')
            elif stage == 'group_a' or 'group_a' not in stages:
                if group_a is not None:
                    raise ValueError('Unexpected hints.')
                hint_data = None
            else:
                hint_data = project_group_a_hints(plan, group_a).model_dump()
            template = Template(bundle.group_template)
            required = {'output_language', 'requested_modules_json', 'meeting_context_json', 'transcript_segments_json', 'module_instructions'}
            if stage in SUMMARY_STAGES:
                required.add('unverified_group_a_hints_json')
            ids = [m.group('named') or m.group('braced') for m in template.pattern.finditer(bundle.group_template) if m.group('named') or m.group('braced')]
            if not template.is_valid() or set(ids) != required or len(ids) != len(required):
                raise ValueError('Invalid placeholders.')
            request = plan.request
            values = {'output_language': request.extraction.output_language, 'requested_modules_json': PromptRenderer._serialize(list(mask)), 'meeting_context_json': PromptRenderer._serialize(PromptRenderer._meeting_context(request)), 'transcript_segments_json': PromptRenderer._serialize(PromptRenderer._transcript_segments(request)), 'module_instructions': '\n\n'.join(text for _, text in bundle.module_templates)}
            if stage in SUMMARY_STAGES:
                values['unverified_group_a_hints_json'] = PromptRenderer._serialize(hint_data)
            user = template.substitute(values)
            provider_request = ProviderRequest(messages=[ProviderMessage(role='system', content=bundle.system_template), ProviderMessage(role='user', content=user)], structured_output_mode='json_object', temperature=0, max_output_tokens=self._budgets[stage])
            return RenderedGroupedPrompt(stage, mask, bundle.prompt_version, bundle.candidate_schema_version, provider_request)
        except (ValueError, TypeError, KeyError, AttributeError, PromptRegistryError):
            raise PromptRendererError('Grouped prompt could not be rendered.') from None
