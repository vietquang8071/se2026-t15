"""Internal extraction followed by one mandatory shared V15 verification."""
import asyncio
import math

from app.core.errors import ExtractionServiceError
from app.prompts.registry import PromptRegistryError, validate_grouped_evidence_bundle
from app.providers.errors import ProviderConfigurationError
from app.services.grouped_execution_models import RequestStageDiagnostics
from app.services.grouped_orchestration import _check_deadline
from app.services.grouped_planning import preflight_grouped_request
from app.services.preflight import PromptPreparationError, SummaryDurationNotRepresentableError, UnsupportedExtractionCapabilityError


class GroupedVerificationOrchestrator:
    def __init__(self, extraction_orchestrator, verifier, registry):
        self._extraction = extraction_orchestrator
        self._verifier = verifier
        self._registry = registry

    async def run(self, request, *, deadline=None, diagnostics_factory=None):
        loop = asyncio.get_running_loop()
        if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
            raise ValueError('Invalid request deadline.')
        timeout = self._extraction._request_timeout
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise ExtractionServiceError(code='PROVIDER_CONFIGURATION_ERROR') from None
        local_deadline = loop.time() + timeout
        effective = min(local_deadline, deadline) if deadline is not None else local_deadline
        _check_deadline(effective)
        try:
            request = preflight_grouped_request(request)
        except (UnsupportedExtractionCapabilityError, SummaryDurationNotRepresentableError):
            raise ExtractionServiceError(code='VALIDATION_ERROR') from None
        except PromptPreparationError:
            raise ExtractionServiceError(code='PROVIDER_CONFIGURATION_ERROR') from None
        try:
            self._verifier.check_configuration(self._extraction)
            bundle = self._registry.get_grouped_evidence('evidence-v1.5')
            validate_grouped_evidence_bundle(bundle)
        except (PromptRegistryError, ProviderConfigurationError, ValueError, TypeError, AttributeError):
            raise ExtractionServiceError(code='PROVIDER_CONFIGURATION_ERROR') from None
        _check_deadline(effective)
        collectors = []
        def make_collector(context):
            collector = RequestStageDiagnostics(context) if diagnostics_factory is None else diagnostics_factory(context)
            collectors.append(collector)
            return collector
        extraction = await self._extraction.run(request, deadline=effective, diagnostics_factory=make_collector, _verification_required=True)
        _check_deadline(effective)
        return await self._verifier.verify(extraction, bundle, deadline=effective, diagnostics=collectors[0])
