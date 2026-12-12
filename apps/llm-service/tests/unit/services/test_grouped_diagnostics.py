import asyncio

import pytest

from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError
from app.providers.errors import ProviderFailureError, ProviderTimeoutError, ProviderTruncatedResponseError
from app.services.grouped_diagnostics import EvaluationTraceSession
from app.services.validation_models import EvidenceVerificationFailure


@pytest.mark.parametrize(('error', 'kind', 'code', 'category'), [
    (ProviderFailureError(), 'failed', 'PROVIDER_FAILURE', 'provider_failure'),
    (ProviderTimeoutError(), 'failed', 'PROVIDER_TIMEOUT', 'provider_timeout'),
    (ProviderTruncatedResponseError(), 'failed', 'PROVIDER_FAILURE', 'provider_truncated'),
    (ExtractionRequestTimeoutError(), 'failed', 'REQUEST_TIMEOUT', 'request_timeout'),
    (asyncio.CancelledError(), 'cancelled', None, 'cancelled'),
    (ExtractionServiceError(code='INVALID_STRUCTURED_OUTPUT'), 'failed', 'INVALID_STRUCTURED_OUTPUT', 'verdict_schema_invalid'),
    (ExtractionServiceError(code='INTERNAL_ERROR'), 'failed', 'INTERNAL_ERROR', 'internal_invariant'),
    (EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'safe', diagnostic_category='strict_absence_failed'),
     'failed', 'UNVERIFIED_EVIDENCE', 'strict_absence_failed'),
    (EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'safe', diagnostic_category='unsafe_conflict'),
     'failed', 'UNVERIFIED_EVIDENCE', 'unsafe_conflict'),
    (EvidenceVerificationFailure('UNVERIFIED_EVIDENCE', 'safe', diagnostic_category='representative_unavailable'),
     'failed', 'UNVERIFIED_EVIDENCE', 'representative_unavailable'),
])
def test_terminal_failure_categories_are_sanitized(error, kind, code, category):
    outcome = EvaluationTraceSession._failure(error)
    assert (outcome.kind, outcome.error_code, outcome.failure_category) == (kind, code, category)
