"""Typed, unverified claim identities for grouped source preparation."""

import re
from dataclasses import dataclass, field
from typing import Literal

ClaimType = Literal['overview', 'key_topic', 'task', 'owner', 'priority', 'context',
                    'raw_due_expression', 'temporal_context', 'decision', 'active_state',
                    'rationale', 'alternatives_considered', 'issue_or_question', 'unresolved_state',
                    'raised_by', 'blocker_severity', 'absence']
ABSENCE_PROPOSITION = 'No qualifying artifact for this requested module exists in the complete transcript under the applicable business rules.'
DECISION_ACTIVE_STATE_PROPOSITION = 'The decision was finalized by evidenced authority or consensus and remains effective within its stated scope at the end of the meeting.'
ISSUE_UNRESOLVED_STATE_PROPOSITION = 'The issue represented by this target remains unresolved within its stated scope at the end of the meeting.'


@dataclass(frozen=True, slots=True)
class GroupedClaimIdentity:
    request_id: str
    transcript_revision_id: str
    claim_id: str
    target_id: str
    module: Literal['meeting_summary', 'action_items', 'decision_log', 'open_issues']
    claim_type: ClaimType
    content: str = field(repr=False)
    source_segment_ids: tuple[str, ...] = field(repr=False)

    def __post_init__(self):
        if (not isinstance(self.request_id, str) or not self.request_id.strip()
                or not isinstance(self.transcript_revision_id, str) or not self.transcript_revision_id.strip()
                or not isinstance(self.claim_id, str) or not isinstance(self.target_id, str)
                or not isinstance(self.module, str) or not isinstance(self.claim_type, str)
                or not isinstance(self.content, str) or not self.content.strip()
                or type(self.source_segment_ids) is not tuple
                or any(not isinstance(s, str) or not s.strip() for s in self.source_segment_ids)
                or len(set(self.source_segment_ids)) != len(self.source_segment_ids)):
            raise ValueError('Invalid grouped claim.')
        if self.module == 'meeting_summary':
            valid = ((self.target_id, self.claim_id, self.claim_type) == ('summary', 'summary.overview', 'overview')
                     or (re.fullmatch(r'summary\.key_topics\[(0|[1-9][0-9]*)\]', self.target_id) is not None
                         and self.claim_id == self.target_id and self.claim_type == 'key_topic'))
        elif self.module == 'action_items':
            if self.claim_type == 'absence':
                valid = (self.target_id == 'actions' and self.claim_id == 'actions.absence'
                         and self.content == ABSENCE_PROPOSITION and not self.source_segment_ids)
            else:
                valid = (re.fullmatch(r'actions\[(0|[1-9][0-9]*)\]', self.target_id) is not None
                         and self.claim_type in {'task', 'owner', 'priority', 'context', 'raw_due_expression', 'temporal_context'}
                         and self.claim_id == f'{self.target_id}.{self.claim_type}')
        elif self.module == 'decision_log':
            if self.claim_type == 'absence':
                valid = (self.target_id == 'decisions' and self.claim_id == 'decisions.absence'
                         and self.content == ABSENCE_PROPOSITION and not self.source_segment_ids)
            else:
                valid = (re.fullmatch(r'decisions\[(0|[1-9][0-9]*)\]', self.target_id) is not None
                         and self.claim_type in {'decision', 'active_state', 'rationale', 'alternatives_considered'}
                         and self.claim_id == f'{self.target_id}.{self.claim_type}'
                         and (self.claim_type != 'active_state' or self.content == DECISION_ACTIVE_STATE_PROPOSITION))
        elif self.module == 'open_issues':
            if self.claim_type == 'absence':
                valid = (self.target_id == 'issues' and self.claim_id == 'issues.absence'
                         and self.content == ABSENCE_PROPOSITION and not self.source_segment_ids)
            else:
                valid = (re.fullmatch(r'issues\[(0|[1-9][0-9]*)\]', self.target_id) is not None
                         and self.claim_type in {'issue_or_question', 'unresolved_state', 'raised_by', 'blocker_severity'}
                         and self.claim_id == f'{self.target_id}.{self.claim_type}'
                         and (self.claim_type != 'unresolved_state'
                              or self.content == ISSUE_UNRESOLVED_STATE_PROPOSITION))
        else:
            valid = False
        if not valid or (self.claim_type != 'absence' and not self.source_segment_ids):
            raise ValueError('Invalid grouped claim.')
