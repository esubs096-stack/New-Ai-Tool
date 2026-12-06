"""ASGI entry point for A64 Architect AI T0 backend."""

from a64.api.app import create_app

app = create_app()
