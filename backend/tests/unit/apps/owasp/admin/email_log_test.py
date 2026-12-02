"""Tests for email log admin."""

from unittest.mock import MagicMock

from django.contrib import admin
from django.contrib.admin.sites import AdminSite

from apps.owasp.admin import EmailLogAdmin
from apps.owasp.models.email_log import EmailLog


class TestEmailLogAdmin:
    """Test EmailLogAdmin configuration."""

    def test_model_is_registered(self):
        """Test admin package wiring registers the model."""
        assert EmailLog in admin.site._registry
        assert isinstance(admin.site._registry[EmailLog], EmailLogAdmin)

    def test_admin_configuration(self):
        """Test admin configuration matches expected setup."""
        site = AdminSite()
        admin_instance = EmailLogAdmin(EmailLog, site)

        assert admin_instance.list_display == (
            "user",
            "snapshot",
            "status",
            "error_message",
            "created_at",
        )
        assert admin_instance.list_filter == ("status", "created_at")
        assert admin_instance.list_select_related == (
            "snapshot",
            "user",
        )
        assert admin_instance.search_fields == ("user__email",)

    def test_has_no_add_permission(self):
        """Test admin prevents manual creation."""
        site = AdminSite()
        admin_instance = EmailLogAdmin(EmailLog, site)
        request = MagicMock()

        assert admin_instance.has_add_permission(request) is False

    def test_has_no_delete_permission(self):
        """Test admin prevents deletion to preserve duplicate-send protection."""
        site = AdminSite()
        admin_instance = EmailLogAdmin(EmailLog, site)
        request = MagicMock()

        assert admin_instance.has_delete_permission(request) is False
        assert admin_instance.has_delete_permission(request, obj=MagicMock()) is False

    def test_readonly_fields(self):
        """Test all fields are readonly."""
        site = AdminSite()
        admin_instance = EmailLogAdmin(EmailLog, site)

        assert admin_instance.readonly_fields == (
            "user",
            "snapshot_subscription",
            "snapshot",
            "status",
            "error_message",
            "created_at",
        )
