"""Production ASGI entrypoint."""

from app.application import create_app

app = create_app()
