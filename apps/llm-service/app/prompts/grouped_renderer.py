"""Provider-neutral rendering of unverified grouped extraction input."""

from dataclasses import dataclass
from string import Template

from pydantic import Field, field_validator

from app.core.config import Settings
from app.prompts.registry import GroupedPromptBundle, PromptRegistry, PromptRegistryError
from app.prompts.renderer import PromptRenderer, PromptRendererError
from app.providers.models import ProviderMessage, ProviderRequest
from app.schemas.candidates import _raw_candidate_data
from app.schemas.common import ContractModel, NonBlankString, OpaqueId, ensure_unique
from app.services.grouped_planning import GroupedExtractionPlan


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


@dataclass(frozen=True, slots=True)
class RenderedGroupedPrompt:
    stage: str
    modules: tuple[str, ...]
    prompt_version: str
    candidate_schema_version: str
    provider_request: ProviderRequest


class GroupedPromptRenderer:
    def __init__(self, settings: Settings) -> None:
        self._budgets = {'group_a': settings.openrouter_group_a_max_output_tokens, 'group_b': settings.openrouter_group_b_max_output_tokens}

    def render(self, plan: GroupedExtractionPlan, bundle: GroupedPromptBundle, *, hints: GroupAHints | None = None) -> RenderedGroupedPrompt:
        try:
            plan.validate()
            stages = dict(plan.stages)
            stage = bundle.stage
            mask = stages[stage]
            if bundle.prompt_version != plan.profile.extraction or bundle.candidate_schema_version != plan.profile.candidate or tuple(name for name, _ in bundle.module_templates) != mask:
                raise ValueError('Incompatible bundle.')
            if bundle != PromptRegistry().get_grouped(plan.profile.extraction, stage, mask):
                raise ValueError('Incompatible prompt resources.')
            if stage == 'group_a' or 'group_a' not in stages:
                if hints is not None:
                    raise ValueError('Unexpected hints.')
                hint_data = None
            else:
                if type(hints) is not GroupAHints:
                    raise ValueError('Hints are required.')
                checked = GroupAHints.model_validate(_raw_candidate_data(hints))
                for name, module in [('decisions', 'decision_log'), ('open_issues', 'open_issues'), ('actions', 'action_items')]:
                    if (getattr(checked, name) is not None) != (module in stages['group_a']):
                        raise ValueError('Hint mask mismatch.')
                hint_data = checked.model_dump()
            template = Template(bundle.group_template)
            required = {'output_language', 'requested_modules_json', 'meeting_context_json', 'transcript_segments_json', 'module_instructions'}
            if stage == 'group_b':
                required.add('unverified_group_a_hints_json')
            ids = [m.group('named') or m.group('braced') for m in template.pattern.finditer(bundle.group_template) if m.group('named') or m.group('braced')]
            if not template.is_valid() or set(ids) != required or len(ids) != len(required):
                raise ValueError('Invalid placeholders.')
            request = plan.request
            values = {'output_language': request.extraction.output_language, 'requested_modules_json': PromptRenderer._serialize(list(mask)), 'meeting_context_json': PromptRenderer._serialize(PromptRenderer._meeting_context(request)), 'transcript_segments_json': PromptRenderer._serialize(PromptRenderer._transcript_segments(request)), 'module_instructions': '\n\n'.join(text for _, text in bundle.module_templates)}
            if stage == 'group_b':
                values['unverified_group_a_hints_json'] = PromptRenderer._serialize(hint_data)
            user = template.substitute(values)
            provider_request = ProviderRequest(messages=[ProviderMessage(role='system', content=bundle.system_template), ProviderMessage(role='user', content=user)], structured_output_mode='json_object', temperature=0, max_output_tokens=self._budgets[stage])
            return RenderedGroupedPrompt(stage, mask, bundle.prompt_version, bundle.candidate_schema_version, provider_request)
        except (ValueError, TypeError, KeyError, AttributeError, PromptRegistryError):
            raise PromptRendererError('Grouped prompt could not be rendered.') from None
