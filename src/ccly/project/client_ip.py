"""Resolve the client IP used by rate limiting and login lockout."""

from __future__ import annotations

from django.conf import settings
from ipware import get_client_ip


def _proxy_configured() -> bool:
    trusted = getattr(settings, "CCLY_IPWARE_PROXY_TRUSTED_IPS", None) or []
    count = getattr(settings, "CCLY_IPWARE_PROXY_COUNT", None)
    return bool(trusted) or count is not None


def client_ip(request) -> str | None:
    """Return the client IP, or None when ipware cannot resolve one.

    Without trusted proxies or a proxy count, only ``REMOTE_ADDR`` is read so a
    client cannot choose its address with ``X-Forwarded-For``. When either
    proxy setting is present, ipware reads ``X-Forwarded-For`` and then
    ``REMOTE_ADDR``.
    """
    if _proxy_configured():
        header_order = ("HTTP_X_FORWARDED_FOR", "REMOTE_ADDR")
        trusted = getattr(settings, "CCLY_IPWARE_PROXY_TRUSTED_IPS", None) or None
        count = getattr(settings, "CCLY_IPWARE_PROXY_COUNT", None)
    else:
        header_order = ("REMOTE_ADDR",)
        trusted = None
        count = None
    ip, _routable = get_client_ip(
        request,
        proxy_trusted_ips=trusted,
        proxy_count=count,
        request_header_order=header_order,
    )
    return ip


class ClientIpMiddleware:
    """Write the resolved client IP back to ``REMOTE_ADDR``."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resolved = client_ip(request)
        if resolved:
            request.META["REMOTE_ADDR"] = resolved
        return self.get_response(request)
