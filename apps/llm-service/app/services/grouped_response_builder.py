"""Build Contract v1 only from fully revalidated grouped publication state."""

from dataclasses import asdict
from datetime import datetime, timezone
import json

from app.schemas.response import (ActionItem, DecisionArtifact, ExtractionModules, ExtractionResponse,
    KeyTopic, MeetingSummary, OpenIssue, ProcessingMetadata, TokenUsage, validate_response_for_request)
from app.services.grouped_final_publication import GroupedValidatedExtraction
from app.services.response_builder import ResponseBuilder
from app.services.validation_models import ResponseConstructionFailure


class GroupedResponseBuilder:
    def build(self, extraction: GroupedValidatedExtraction) -> ExtractionResponse:
        try:
            if type(extraction) is not GroupedValidatedExtraction:
                raise ValueError()
            extraction.validate()
            verified = extraction.verified
            request = verified.extraction.source_validated.plan.request
            extraction_stages = verified.extraction.stage_metadata
            stages = extraction_stages + (verified.verification_metadata,)
            first = stages[0]
            if len(extraction_stages) == 0:
                raise ValueError('Probe cannot publish a public response.')
            summary = None
            if extraction.summary is not None:
                summary = MeetingSummary(
                    title=request.meeting.title, date=request.meeting.anchor_date.isoformat(),
                    duration_minutes=round(request.meeting.duration_seconds / 60, 2),
                    participants=[p.display_name for p in request.meeting.participants],
                    overview=extraction.summary.overview,
                    key_topics=[KeyTopic(topic=t.topic, brief_discussion=t.brief_discussion,
                        source_segment_ids=list(t.source_segment_ids), needs_review=False, review_reasons=[])
                        for t in extraction.topics],
                    source_segment_ids=list(extraction.summary.source_segment_ids),
                    needs_review=False, review_reasons=[])
            actions = None
            if 'action_items' in request.extraction.requested_modules:
                starts = {segment.id: segment.start for segment in request.transcript.segments}
                ordered = []
                for item in extraction.actions:
                    sources = json.loads(item.source.original_candidate_json)['source_segment_ids']
                    start = min(starts[source] for source in sources)
                    index = int(item.target_id.removeprefix('actions[').removesuffix(']'))
                    ordered.append((start, index, item, sources))
                ordered.sort(key=lambda x: (x[0], x[1]))
                actions = []
                for number, (start, _, item, sources) in enumerate(ordered, 1):
                    resolution = item.publication_resolution
                    resolution_data = asdict(resolution) if resolution is not None else None
                    if resolution_data is not None:
                        resolution_data['source_segment_ids'] = list(resolution.source_segment_ids)
                    actions.append(ActionItem(id=f'ACT-{number:03d}', task=item.source.task,
                        owner=item.owner, raw_due_expression=item.raw_due_expression,
                        due_date=resolution.resolved_date if resolution else None,
                        due_date_resolution=resolution_data, priority=item.priority, context=item.context,
                        source_timestamp=ResponseBuilder._format_timestamp(start), source_segment_ids=sources,
                        needs_review=bool(item.review_reasons), review_reasons=list(item.review_reasons)))
            decisions = None
            if 'decision_log' in request.extraction.requested_modules:
                starts = {segment.id: segment.start for segment in request.transcript.segments}
                ordered = []
                for item in extraction.decisions:
                    sources = json.loads(item.source.original_candidate_json)['source_segment_ids']
                    start = min(starts[source] for source in sources)
                    index = int(item.target_id.removeprefix('decisions[').removesuffix(']'))
                    ordered.append((start, index, item, sources))
                ordered.sort(key=lambda x: (x[0], x[1]))
                decisions = [DecisionArtifact(id=f'DEC-{number:03d}', decision=item.decision,
                    rationale=item.rationale, alternatives_considered=item.alternatives_considered,
                    source_timestamp=ResponseBuilder._format_timestamp(start), source_segment_ids=sources,
                    needs_review=bool(item.review_reasons), review_reasons=list(item.review_reasons))
                    for number, (start, _, item, sources) in enumerate(ordered, 1)]
            open_issues = None
            if 'open_issues' in request.extraction.requested_modules:
                starts = {segment.id: segment.start for segment in request.transcript.segments}
                ordered = []
                for item in extraction.issues:
                    sources = json.loads(item.source.original_candidate_json)['source_segment_ids']
                    start = min(starts[source] for source in sources)
                    index = int(item.target_id.removeprefix('issues[').removesuffix(']'))
                    ordered.append((start, index, item, sources))
                ordered.sort(key=lambda x: (x[0], x[1]))
                open_issues = [OpenIssue(id=f'ISS-{number:03d}', issue_or_question=item.issue_or_question,
                    raised_by=item.raised_by, blocker_severity=item.blocker_severity, status='Unresolved',
                    source_timestamp=ResponseBuilder._format_timestamp(start), source_segment_ids=sources,
                    needs_review=bool(item.review_reasons), review_reasons=list(item.review_reasons))
                    for number, (start, _, item, sources) in enumerate(ordered, 1)]
            usage = None if any(s.token_usage is None for s in stages) else TokenUsage(
                input_tokens=sum(s.token_usage.input_tokens for s in stages),
                output_tokens=sum(s.token_usage.output_tokens for s in stages))
            processing = ProcessingMetadata(provider=first.provider, model_id=first.returned_model_id,
                prompt_version=('combined-v1' if first.stage == 'combined_extraction' else first.profile.extraction), evidence_prompt_version=first.profile.evidence,
                started_at=first.started_at.isoformat().replace('+00:00', 'Z'),
                completed_at=max(datetime.now(timezone.utc), *(s.completed_at for s in stages)).isoformat().replace('+00:00', 'Z'),
                token_usage=usage)
            response = ExtractionResponse(contract_version=request.contract_version, request_id=request.request_id,
                status='completed', meeting_id=request.meeting.id, transcript_revision_id=request.transcript.revision_id,
                requested_modules=list(request.extraction.requested_modules),
                modules=ExtractionModules(meeting_summary=summary, action_items=actions, decision_log=decisions,
                    open_issues=open_issues, follow_up_items=None, timeline_events=None), processing=processing)
            validate_response_for_request(request, response)
            response.processing.completed_at = max(datetime.now(timezone.utc), *(s.completed_at for s in stages))
            return validate_response_for_request(request, response)
        except Exception:
            raise ResponseConstructionFailure('INTERNAL_ERROR', 'Grouped response construction failed.') from None
