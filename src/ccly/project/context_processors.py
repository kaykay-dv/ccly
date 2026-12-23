def admin_idle_url(path: str, app_names: list[str]) -> str:
    """Keepalive URL for an admin path, or empty when the path is not the admin."""
    for name in app_names:
        prefix = f"/{name}/m/"
        if path.startswith(prefix):
            return f"{prefix}idle/"
    return ""


def admin_otp_backup_new_url(path: str, app_names: list[str]) -> str:
    """Regenerate-backup-codes URL for an admin path, or empty otherwise."""
    for name in app_names:
        prefix = f"/{name}/m/"
        if path.startswith(prefix):
            return f"{prefix}otp/backup/new/"
    return ""


def admin_brand(request):
    """Expose the admin title, logo, debug flag, and idle-logout settings."""
    from django.conf import settings
    from django.contrib import admin

    two_factor = bool(getattr(settings, "CCLY_2FA", False))
    path = getattr(request, "path", "")
    apps = getattr(settings, "CCLY_APPS", [])
    return {
        "site_header": admin.site.site_header,
        "site_title": admin.site.site_title,
        "CCLY_LOGO": getattr(settings, "CCLY_LOGO", ""),
        "CCLY_HEADER_PARTS": getattr(settings, "CCLY_HEADER_PARTS", []),
        "debug": bool(getattr(settings, "DEBUG", False)),
        "CCLY_ADMIN_IDLE_SECONDS": getattr(settings, "CCLY_ADMIN_IDLE_SECONDS", 0),
        "CCLY_ADMIN_IDLE_URL": admin_idle_url(path, apps),
        "CCLY_SESSION_COOKIE_NAME": getattr(settings, "SESSION_COOKIE_NAME", ""),
        "CCLY_2FA": two_factor,
        "CCLY_OTP_BACKUP_NEW_URL": admin_otp_backup_new_url(path, apps) if two_factor else "",
    }
