"""Admin registration for EmailLog model."""

from django.contrib import admin

from apps.owasp.models.email_log import EmailLog


class EmailLogAdmin(admin.ModelAdmin):
    """Admin for EmailLog model."""

    list_display = ("user", "snapshot", "status", "error_message", "created_at")
    list_filter = ("status", "created_at")
    list_select_related = ("snapshot", "user")
    search_fields = ("user__email",)
    readonly_fields = (
        "user",
        "snapshot_subscription",
        "snapshot",
        "status",
        "error_message",
        "created_at",
    )

    def has_add_permission(self, request):
        """Prevent manual creation of email logs."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Prevent deletion of email logs to preserve duplicate-send protection."""
        return False


admin.site.register(EmailLog, EmailLogAdmin)
