from django.conf import settings
from django.db import models


class AdminTOTPDevice(models.Model):
    """An authenticator secret used for Django admin login."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_totp_devices",
    )
    secret = models.CharField(max_length=64)
    confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                name="ccly_project_one_admin_totp_device_per_user",
            )
        ]
        verbose_name = "admin TOTP device"
        verbose_name_plural = "admin TOTP devices"

    def __str__(self) -> str:
        state = "active" if self.confirmed else "pending"
        return f"{self.user} ({state})"


class AdminTOTPBackupCode(models.Model):
    """A hashed one-time code that can replace a lost authenticator."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_totp_backup_codes",
    )
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "admin TOTP backup code"
        verbose_name_plural = "admin TOTP backup codes"

    def __str__(self) -> str:
        return f"{self.user} backup code"
