from django.contrib import admin

from ccly.project.models import AdminTOTPBackupCode, AdminTOTPDevice


@admin.register(AdminTOTPDevice)
class AdminTOTPDeviceAdmin(admin.ModelAdmin):
    list_display = ("user", "confirmed", "created_at", "unused_backup_codes")
    list_filter = ("confirmed",)
    search_fields = ("user__username", "user__email")
    readonly_fields = ("user", "confirmed", "created_at", "unused_backup_codes")
    exclude = ("secret",)
    ordering = ("user__username",)

    @admin.display(description="unused backup codes")
    def unused_backup_codes(self, obj: AdminTOTPDevice) -> int:
        return AdminTOTPBackupCode.objects.filter(user=obj.user).count()
