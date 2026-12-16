"""Explicit development composition for the grouped extraction pipeline."""

import asyncio

from app.core.errors import ExtractionRequestTimeoutError, ExtractionServiceError, SAFE_EXTRACTION_ERROR_MESSAGES
from app.providers.errors import ProviderError
from app.services.grouped_orchestration import _check_deadline
from app.services.pipeline_profile import FOUR_MODULE_PROFILE
from app.services.preflight import SummaryDurationNotRepresentableError, UnsupportedExtractionCapabilityError
from app.services.validation_models import ValidationStageFailure
from app.services.verified_extraction import VerifiedExtractionService


class GroupedExtractionService:
    def __init__(self, *, verification_orchestrator, publication_processor, response_builder, timeout_seconds,
                 evaluation_trace_factory=None, profile=FOUR_MODULE_PROFILE):
        self._profile = profile
        self._verification_orchestrator = verification_orchestrator
        self._publication_processor = publication_processor
        self._response_builder = response_builder
        self._timeout_seconds = timeout_seconds
        self._evaluation_trace_factory = evaluation_trace_factory

    async def extract(self, request):
        deadline = asyncio.get_running_loop().time() + self._timeout_seconds
        trace = self._evaluation_trace_factory(request) if self._evaluation_trace_factory is not None else None
        try:
            try:
                async with asyncio.timeout_at(deadline):
                    if trace is None:
                        verified = await self._verification_orchestrator.run(request, deadline=deadline)
                    else:
                        verified = await self._verification_orchestrator.run(
                            request, deadline=deadline, diagnostics_factory=trace.make_stage_diagnostics)
                    _check_deadline(deadline)
                    process_with_diagnostics = getattr(self._publication_processor, 'process_with_diagnostics', None)
                    validated = (process_with_diagnostics(verified, trace) if trace is not None and callable(process_with_diagnostics)
                                 else self._publication_processor.process(verified))
                    _check_deadline(deadline)
                    response = self._response_builder.build(validated)
                    _check_deadline(deadline)
                    if trace is not None:
                        try:
                            trace.finish_success(validated, response)
                        except Exception:
                            pass
                    return response
            except BaseException as error:
                if trace is not None:
                    try:
                        trace_error = error
                        if (isinstance(error, (asyncio.CancelledError, TimeoutError))
                                and asyncio.get_running_loop().time() >= deadline):
                            trace_error = ExtractionRequestTimeoutError('Request deadline exceeded.')
                        trace.finish_failure(trace_error)
                    except Exception:
                        pass
                raise
        except TimeoutError:
            raise ExtractionRequestTimeoutError from None
        except (SummaryDurationNotRepresentableError, UnsupportedExtractionCapabilityError):
            raise ExtractionServiceError(code='VALIDATION_ERROR') from None
        except ProviderError as error:
            import math
            retry = getattr(error, 'retry_after_seconds', None)
            if isinstance(retry, bool) or not isinstance(retry, (int, float)) or not math.isfinite(retry) or not 0 < retry <= 86400:
                retry = None
            VerifiedExtractionService._raise_public(error.code if error.code in SAFE_EXTRACTION_ERROR_MESSAGES else 'PROVIDER_FAILURE',
                retryable=error.retryable is True, retry_after_seconds=retry)
        except ValidationStageFailure as error:
            raise ExtractionServiceError(code=error.code if error.code in SAFE_EXTRACTION_ERROR_MESSAGES else 'INTERNAL_ERROR') from None
