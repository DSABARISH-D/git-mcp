"""Public ASGI entry point. Never inherit a local repository, token or Ollama model."""

import os

from git_mcp.chat import create_app


def public_hosts() -> frozenset[str]:
    """Use only domains assigned by the host. An empty set denies all requests."""
    return frozenset(
        os.environ[name].lower()
        for name in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_URL", "VERCEL_BRANCH_URL")
        if os.environ.get(name)
    )


app = create_app(public_hosts=public_hosts())
