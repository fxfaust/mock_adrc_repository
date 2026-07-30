"""Shared .env loading and fail-fast env var access for pipeline scripts."""

import os

from dotenv import load_dotenv

load_dotenv()


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Required environment variable {name!r} is not set. "
            "Copy .env.example to .env and fill in values, or set it in your environment."
        )
    return value
