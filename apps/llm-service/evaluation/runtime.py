"""Loopback-only ASGI launcher with an authenticated evaluation identity route."""

from __future__ import annotations

import argparse

from fastapi import Depends

from app.api.dependencies import require_service_token
from app.core.config import Settings
from app.application import create_app
from app.services.pipeline_profile import TEMPORAL_PROFILE
from evaluation.provenance import RUNTIME_IDENTITY_PATH, build_runtime_identity


def create_evaluation_app(*, settings: Settings | None = None):
    runtime_settings = settings or Settings()
    application = create_app(settings=runtime_settings, profile=TEMPORAL_PROFILE)
    identity = build_runtime_identity(
        runtime_settings,
        service=application.state.extraction_service,
        require_clean=True,
    )

    @application.get(
        RUNTIME_IDENTITY_PATH,
        include_in_schema=False,
        dependencies=[Depends(require_service_token)],
    )
    async def runtime_identity() -> dict[str, object]:
        return identity

    return application


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the authenticated local evaluation runtime.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    settings = Settings()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("Evaluation runtime must bind to loopback.")
    import uvicorn

    uvicorn.run(
        create_evaluation_app(settings=settings),
        host=args.host,
        port=args.port or settings.llm_service_port,
        log_level=settings.llm_service_log_level.lower(),
    )


if __name__ == "__main__":
    main()
