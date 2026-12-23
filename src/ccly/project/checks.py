"""Startup checks for settings advertised by apps."""

from __future__ import annotations

import os

from django.conf import settings
from django.core.checks import Error, register

from ccly.env import advertised


@register
def check_two_factor_required(app_configs, **kwargs):
    """Refuse to start when 2FA is switched off outside debug."""
    raw = os.environ.get("CCLY_2FA")
    requested_off = raw is not None and raw.strip().lower() not in {"", "1", "true", "yes", "on"}
    if requested_off and not settings.DEBUG:
        return [
            Error(
                "CCLY_2FA can be false only when CCLY_DEBUG is true.",
                hint="Set CCLY_2FA=true, or enable debug for a local site.",
                id="ccly.E002",
            )
        ]
    return []


@register
def check_advertised_env(app_configs, **kwargs):
    """Fail startup when a required app setting is missing from the environment."""
    errors = []
    for item in advertised():
        if not item.required:
            continue
        raw = os.environ.get(item.name)
        if raw is not None and raw.strip() != "":
            continue
        where = f" Declared in {item.module}." if item.module else ""
        errors.append(
            Error(
                f"{item.name} is required but is not set.{where}",
                hint=f"Add {item.name}=... to the site .env file.",
                id="ccly.E001",
            )
        )
    return errors
