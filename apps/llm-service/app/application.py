"""FastAPI application factory for the standalone LLM Service."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError, ResponseValidationError

from app.api.routes import router
from app.core.config import Settings
from app.core.errors import (
    AuthenticationRequiredError,
    ExtractionRequestTimeoutError,
    ExtractionServiceError,
    ExtractionUnavailableError,
    authentication_required_handler,
    extraction_timeout_handler,
    extraction_service_error_handler,
    extraction_unavailable_handler,
    request_validation_handler,
    response_validation_handler,
)
from app.core.middleware import (
    ExtractionRequestBoundaryMiddleware,
    SafeUnhandledErrorMiddleware,
)
from app.services.extraction import ExtractionService
from app.services.factory import create_draft_extraction_service, create_verified_extraction_service
from app.services.notification import CompletionNotifier, NoOpCompletionNotifier
from app.services.pipeline_profile import PipelineProfile


def create_app(
    *,
    settings: Settings | None = None,
    extraction_service: ExtractionService | None = None,
    completion_notifier: CompletionNotifier | None = None,
    profile: PipelineProfile | None = None,
) -> FastAPI:
    """Create an isolated ASGI application with injectable runtime dependencies."""

    runtime_settings = settings or Settings()
    if (
        extraction_service is not None
        and profile is not None
        and getattr(extraction_service, "_profile", None) != profile
    ):
        raise ValueError("Injected service does not match pipeline profile.")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if runtime_settings.llm_service_token is None:
            raise RuntimeError("LLM_SERVICE_TOKEN must be configured before startup.")
        yield

    application = FastAPI(
        title="Meeting Minutes Assistant LLM Service",
        version="1.0.0",
        openapi_url="/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    application.state.extraction_service = (
        extraction_service
        if extraction_service is not None
        else create_draft_extraction_service(runtime_settings)
        if profile is None
        else create_verified_extraction_service(runtime_settings, profile=profile)
    )
    application.state.completion_notifier = (
        completion_notifier
        if completion_notifier is not None
        else NoOpCompletionNotifier()
    )
    application.add_middleware(
        ExtractionRequestBoundaryMiddleware,
        max_request_bytes=runtime_settings.llm_service_max_request_bytes,
    )
    application.add_middleware(SafeUnhandledErrorMiddleware)
    application.add_exception_handler(RequestValidationError, request_validation_handler)
    application.add_exception_handler(AuthenticationRequiredError, authentication_required_handler)
    application.add_exception_handler(ExtractionUnavailableError, extraction_unavailable_handler)
    application.add_exception_handler(ExtractionRequestTimeoutError, extraction_timeout_handler)
    application.add_exception_handler(ExtractionServiceError, extraction_service_error_handler)
    application.add_exception_handler(ResponseValidationError, response_validation_handler)
    application.include_router(router)
    return application
