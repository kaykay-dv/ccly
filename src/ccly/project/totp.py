"""Admin-only TOTP login, setup, backup codes, and request checks."""

from __future__ import annotations

import secrets
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urlparse

import pyotp
import segno
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from ccly.project.models import AdminTOTPBackupCode, AdminTOTPDevice

SESSION_VERIFIED_KEY = "ccly_admin_otp_verified"
SESSION_BACKUP_CODES_KEY = "ccly_admin_otp_backup_codes"
BACKUP_CODE_COUNT = 8


def two_factor_enabled() -> bool:
    return bool(getattr(settings, "CCLY_2FA", False))


def confirmed_device(user) -> AdminTOTPDevice | None:
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return AdminTOTPDevice.objects.filter(user=user, confirmed=True).first()


def session_verified(request) -> bool:
    return bool(request.session.get(SESSION_VERIFIED_KEY))


def mark_verified(request) -> None:
    request.session[SESSION_VERIFIED_KEY] = True


def clear_verified(request) -> None:
    request.session.pop(SESSION_VERIFIED_KEY, None)


def pending_backup_codes(request) -> list[str]:
    codes = request.session.get(SESSION_BACKUP_CODES_KEY) or []
    return list(codes)


def store_pending_backup_codes(request, codes: list[str]) -> None:
    request.session[SESSION_BACKUP_CODES_KEY] = list(codes)


def clear_pending_backup_codes(request) -> None:
    request.session.pop(SESSION_BACKUP_CODES_KEY, None)


def admin_otp_complete(request) -> bool:
    if not two_factor_enabled():
        return True
    return session_verified(request) and confirmed_device(request.user) is not None


def admin_prefix_for_path(path: str) -> str | None:
    for name in getattr(settings, "CCLY_APPS", []):
        prefix = f"/{name}/m/"
        if path.startswith(prefix):
            return prefix
    return None


def admin_app_for_path(path: str) -> str:
    for name in getattr(settings, "CCLY_APPS", []):
        if path.startswith(f"/{name}/m/"):
            return name
    apps = getattr(settings, "CCLY_APPS", [])
    return apps[0] if apps else "ccly"


def is_admin_logout_path(path: str) -> bool:
    prefix = admin_prefix_for_path(path)
    if prefix is None:
        return False
    return path == f"{prefix}logout/" or path.startswith(f"{prefix}logout/")


def default_admin_home() -> str:
    apps = getattr(settings, "CCLY_APPS", [])
    if apps:
        return f"/{apps[0]}/m/"
    return "/"


def authenticator_issuer(request) -> str:
    """Site host shown as the authenticator issuer.

    otpauth labels use ':' to separate the issuer from the username, and
    Android decodes '%3A' before it splits that label. A host:port issuer
    would therefore show the port as the account name.
    """
    return request.get_host().replace(":", "-")


def _url_allowed(request, candidate: str) -> bool:
    return bool(candidate) and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    )


def is_otp_url(url: str) -> bool:
    path = urlparse(url).path
    prefix = admin_prefix_for_path(path)
    if prefix is None:
        return False
    return path.startswith(prefix + "otp/")


def is_admin_destination(url: str) -> bool:
    path = urlparse(url).path
    prefix = admin_prefix_for_path(path)
    if prefix is None or not path.startswith(prefix):
        return False
    if is_otp_url(url) or is_admin_logout_path(path):
        return False
    return not _otp_exempt(path, prefix)


def safe_next_url(request, fallback: str | None = None) -> str:
    """Return the admin page to open after TOTP, never an OTP step."""
    fallback = fallback or default_admin_home()
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    seen: set[str] = set()
    while candidate and candidate not in seen:
        seen.add(candidate)
        if not _url_allowed(request, candidate):
            break
        if is_admin_destination(candidate):
            return candidate
        candidate = parse_qs(urlparse(candidate).query).get("next", [""])[0]
    current = request.get_full_path()
    if _url_allowed(request, current) and is_admin_destination(current):
        return current
    return fallback


def otp_redirect(request, view_name: str, next_url: str | None = None) -> HttpResponseRedirect:
    target = reverse(view_name)
    next_url = next_url or safe_next_url(request)
    return redirect(f"{target}?{urlencode({'next': next_url})}")


def _pending_device(user) -> AdminTOTPDevice:
    device, created = AdminTOTPDevice.objects.get_or_create(
        user=user,
        defaults={"secret": pyotp.random_base32(), "confirmed": False},
    )
    if created or device.confirmed:
        return device
    if not device.secret:
        device.secret = pyotp.random_base32()
        device.save(update_fields=["secret"])
    return device


def _token_matches(secret: str, token: str) -> bool:
    token = (token or "").strip().replace(" ", "")
    if not token.isdigit():
        return False
    return bool(pyotp.TOTP(secret).verify(token, valid_window=1))


def _normalize_backup_code(code: str) -> str:
    return "".join(ch for ch in (code or "").lower() if ch.isalnum())


def _format_backup_code(raw: str) -> str:
    return f"{raw[:4]}-{raw[4:]}"


def issue_backup_codes(user) -> list[str]:
    """Replace any stored codes and return the new plaintext values once."""
    AdminTOTPBackupCode.objects.filter(user=user).delete()
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        raw = secrets.token_hex(4)
        codes.append(_format_backup_code(raw))
        AdminTOTPBackupCode.objects.create(user=user, code_hash=make_password(raw))
    return codes


def consume_backup_code(user, submitted: str) -> bool:
    normalized = _normalize_backup_code(submitted)
    if len(normalized) != 8:
        return False
    for row in AdminTOTPBackupCode.objects.filter(user=user):
        if check_password(normalized, row.code_hash):
            row.delete()
            return True
    return False


def _otp_page_context(request, **extra):
    context = {
        "next": safe_next_url(request),
        "site_title": admin.site.site_title,
        "site_header": admin.site.site_header,
    }
    context.update(extra)
    return context


class CclyAdminSite(admin.AdminSite):
    """Require a verified TOTP session before the admin grants access."""

    def has_permission(self, request):
        if not super().has_permission(request):
            return False
        if is_admin_logout_path(request.path):
            return True
        return admin_otp_complete(request)

    def login(self, request, extra_context=None):
        response = super().login(request, extra_context=extra_context)
        if (
            two_factor_enabled()
            and request.method == "POST"
            and request.user.is_authenticated
            and request.user.is_staff
            and response.status_code in {301, 302}
        ):
            return otp_redirect(
                request,
                "admin_otp_setup" if confirmed_device(request.user) is None else "admin_otp_verify",
                safe_next_url(request),
            )
        if (
            two_factor_enabled()
            and request.method == "GET"
            and request.user.is_authenticated
            and request.user.is_staff
            and not admin_otp_complete(request)
        ):
            return otp_redirect(
                request,
                "admin_otp_setup" if confirmed_device(request.user) is None else "admin_otp_verify",
                safe_next_url(request),
            )
        return response


class AdminTOTPMiddleware:
    """Keep password-only sessions out of the admin until TOTP is done."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if two_factor_enabled():
            redirected = self._redirect_if_needed(request)
            if redirected is not None:
                return redirected
        return self.get_response(request)

    def _redirect_if_needed(self, request):
        prefix = admin_prefix_for_path(request.path)
        if prefix is None:
            return None
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or not user.is_staff:
            return None
        next_url = safe_next_url(request)
        if (
            pending_backup_codes(request)
            and not _is_backup_display_path(request.path, prefix)
            and not is_admin_logout_path(request.path)
        ):
            return otp_redirect(request, "admin_otp_backup", next_url)
        if _otp_exempt(request.path, prefix):
            return None
        if confirmed_device(user) is None:
            clear_verified(request)
            return otp_redirect(request, "admin_otp_setup", next_url)
        if not session_verified(request):
            return otp_redirect(request, "admin_otp_verify", next_url)
        return None


def _is_backup_display_path(path: str, prefix: str) -> bool:
    return path.startswith(prefix + "otp/backup/") and not path.startswith(
        prefix + "otp/backup/new/"
    )


def _otp_exempt(path: str, prefix: str) -> bool:
    if path.startswith(prefix + "otp/backup/new/"):
        return False
    suffixes = (
        "login/",
        "logout/",
        "password_reset/",
        "reset/",
        "otp/setup/",
        "otp/verify/",
        "otp/qr/",
        "otp/backup/",
    )
    return any(path.startswith(prefix + suffix) for suffix in suffixes)


def _otp_login_required(view):
    decorated = staff_member_required(login_required(view), login_url=settings.LOGIN_URL)
    return never_cache(decorated)


@_otp_login_required
@require_http_methods(["GET", "POST"])
def otp_setup(request):
    if pending_backup_codes(request):
        return otp_redirect(request, "admin_otp_backup")
    if confirmed_device(request.user) is not None:
        if session_verified(request):
            return redirect(safe_next_url(request))
        return otp_redirect(request, "admin_otp_verify")
    device = _pending_device(request.user)
    error = ""
    if request.method == "POST":
        if _token_matches(device.secret, request.POST.get("token", "")):
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            mark_verified(request)
            store_pending_backup_codes(request, issue_backup_codes(request.user))
            return otp_redirect(request, "admin_otp_backup")
        error = "The token is not valid."
    return render(
        request,
        "admin/otp_setup.html",
        _otp_page_context(
            request,
            error=error,
            secret=device.secret,
            qr_url=reverse("admin_otp_qr"),
        ),
    )


@_otp_login_required
@require_http_methods(["GET", "POST"])
def otp_verify(request):
    if pending_backup_codes(request):
        return otp_redirect(request, "admin_otp_backup")
    device = confirmed_device(request.user)
    if device is None:
        return otp_redirect(request, "admin_otp_setup")
    if session_verified(request):
        return redirect(safe_next_url(request))
    error = ""
    if request.method == "POST":
        if _token_matches(device.secret, request.POST.get("token", "")):
            mark_verified(request)
            return redirect(safe_next_url(request))
        error = "The token is not valid."
    return render(
        request,
        "admin/otp_verify.html",
        _otp_page_context(
            request,
            error=error,
            backup_url=f"{reverse('admin_otp_backup')}?{urlencode({'next': safe_next_url(request)})}",
        ),
    )


@_otp_login_required
@require_http_methods(["GET", "POST"])
def otp_backup(request):
    codes = pending_backup_codes(request)
    error = ""
    if codes:
        if request.method == "POST":
            clear_pending_backup_codes(request)
            return redirect(safe_next_url(request))
        return render(
            request,
            "admin/otp_backup.html",
            _otp_page_context(
                request,
                codes=codes,
                showing_codes=True,
                download_url=reverse("admin_otp_backup_download"),
            ),
        )
    if confirmed_device(request.user) is None:
        return otp_redirect(request, "admin_otp_setup")
    if session_verified(request):
        return redirect(safe_next_url(request))
    if request.method == "POST":
        if consume_backup_code(request.user, request.POST.get("backup_code", "")):
            AdminTOTPDevice.objects.filter(user=request.user).delete()
            clear_verified(request)
            return otp_redirect(request, "admin_otp_setup")
        error = "The backup code is not valid."
    return render(
        request,
        "admin/otp_backup.html",
        _otp_page_context(request, error=error, showing_codes=False),
    )


@_otp_login_required
@require_GET
def otp_backup_download(request):
    codes = pending_backup_codes(request)
    if not codes:
        return otp_redirect(request, "admin_otp_backup")
    app_name = admin_app_for_path(request.path)
    body = "".join(f"{code}\n" for code in codes)
    response = HttpResponse(body, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="{app_name}_recovery_codes.txt"'
    )
    return response


@_otp_login_required
@require_http_methods(["GET", "POST"])
def otp_backup_new(request):
    if not admin_otp_complete(request):
        if confirmed_device(request.user) is None:
            return otp_redirect(request, "admin_otp_setup")
        return otp_redirect(request, "admin_otp_verify")
    if request.method == "POST":
        store_pending_backup_codes(request, issue_backup_codes(request.user))
        return otp_redirect(request, "admin_otp_backup")
    return render(
        request,
        "admin/otp_backup_new.html",
        _otp_page_context(request),
    )


@_otp_login_required
@require_GET
def otp_qr(request):
    device = AdminTOTPDevice.objects.filter(user=request.user, confirmed=False).first()
    if device is None:
        return HttpResponse(status=404)
    uri = pyotp.TOTP(device.secret).provisioning_uri(
        name=request.user.get_username(),
        issuer_name=authenticator_issuer(request),
    )
    buffer = BytesIO()
    segno.make(uri, error="m").save(buffer, kind="svg", xmldecl=False, scale=4)
    return HttpResponse(buffer.getvalue(), content_type="image/svg+xml")
