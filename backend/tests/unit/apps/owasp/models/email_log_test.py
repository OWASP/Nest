"""Tests for email log model."""

import importlib
from unittest.mock import MagicMock, patch

import pytest
from django.db import models

from apps.owasp.models.email_log import EmailLog
from apps.owasp.models.snapshot import Snapshot
from apps.owasp.models.snapshot_subscription import SnapshotSubscription

migration_0077 = importlib.import_module(
    "apps.owasp.migrations.0077_emaillog_user_alter_emaillog_snapshot_subscription"
)


class TestEmailLog:
    """Test EmailLog model."""

    def test_str_representation(self):
        """Test string representation with user."""
        log = MagicMock(spec=EmailLog)
        log.user = "testuser"
        log.snapshot_subscription = None
        log.snapshot = MagicMock()
        log.snapshot.key = "2026-W30"
        log.status = EmailLog.Status.SENT

        result = EmailLog.__str__(log)
        assert "testuser" in result
        assert "2026-W30" in result
        assert "sent" in result

    def test_status_choices(self):
        """Test status choices are correctly defined."""
        assert EmailLog.Status.SENT == "sent"
        assert EmailLog.Status.FAILED == "failed"


class TestEmailLogIsDuplicate:
    """Test EmailLog.is_duplicate class method."""

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_is_duplicate_returns_true(self, mock_objects):
        """Test duplicate check returns True only when a SENT log exists."""
        mock_objects.filter.return_value.exists.return_value = True
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)

        result = EmailLog.is_duplicate(snapshot=snapshot, snapshot_subscription=subscription)

        assert result is True
        mock_objects.filter.assert_called_once_with(
            snapshot=snapshot,
            snapshot_subscription=subscription,
            status=EmailLog.Status.SENT,
        )

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_is_not_duplicate(self, mock_objects):
        """Test non-duplicate returns False."""
        mock_objects.filter.return_value.exists.return_value = False
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)

        result = EmailLog.is_duplicate(snapshot=snapshot, snapshot_subscription=subscription)

        assert result is False

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_failed_log_is_not_duplicate(self, mock_objects):
        """Test that a FAILED log does not count as a duplicate — retries are allowed."""
        mock_objects.filter.return_value.exists.return_value = False
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)

        result = EmailLog.is_duplicate(snapshot=snapshot, snapshot_subscription=subscription)

        assert result is False
        mock_objects.filter.assert_called_once_with(
            snapshot=snapshot,
            snapshot_subscription=subscription,
            status=EmailLog.Status.SENT,
        )


class TestEmailLogMarkSent:
    """Test EmailLog.mark_sent class method."""

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_mark_sent(self, mock_objects):
        """Test marking an email as sent."""
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)
        subscription.user = MagicMock()

        EmailLog.mark_sent(snapshot=snapshot, snapshot_subscription=subscription)

        mock_objects.create.assert_called_once_with(
            user=subscription.user,
            snapshot=snapshot,
            snapshot_subscription=subscription,
            status=EmailLog.Status.SENT,
        )


class TestEmailLogMarkFailed:
    """Test EmailLog.mark_failed class method."""

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_mark_failed_with_error_message(self, mock_objects):
        """Test marking an email as failed with error message."""
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)
        subscription.user = MagicMock()

        EmailLog.mark_failed(
            snapshot=snapshot,
            snapshot_subscription=subscription,
            error_message="SMTP connection timeout",
        )

        mock_objects.create.assert_called_once_with(
            user=subscription.user,
            snapshot=snapshot,
            snapshot_subscription=subscription,
            status=EmailLog.Status.FAILED,
            error_message="SMTP connection timeout",
        )

    @patch("apps.owasp.models.email_log.EmailLog.objects")
    def test_mark_failed_default_error(self, mock_objects):
        """Test marking an email as failed with default empty error."""
        snapshot = MagicMock(spec=Snapshot)
        subscription = MagicMock(spec=SnapshotSubscription)
        subscription.user = MagicMock()

        EmailLog.mark_failed(snapshot=snapshot, snapshot_subscription=subscription)

        mock_objects.create.assert_called_once_with(
            user=subscription.user,
            snapshot=snapshot,
            snapshot_subscription=subscription,
            status=EmailLog.Status.FAILED,
            error_message="",
        )


class TestEmailLogMeta:
    """Test EmailLog Meta configuration."""

    def test_unique_constraint_exists(self):
        """Test unique constraint for subscription + snapshot with sent-only condition."""
        constraints = EmailLog._meta.constraints
        constraint_names = {c.name for c in constraints}
        assert "unique_email_per_subscription_snapshot" in constraint_names

        constraint = next(
            c for c in constraints if c.name == "unique_email_per_subscription_snapshot"
        )
        assert set(constraint.fields) == {"snapshot_subscription", "snapshot"}
        assert constraint.condition == models.Q(status="sent")

    def test_snapshot_subscription_on_delete_is_set_null(self):
        """Test snapshot_subscription ForeignKey uses SET_NULL."""
        field = EmailLog._meta.get_field("snapshot_subscription")
        assert field.remote_field.on_delete == models.SET_NULL
        assert field.null is True
        assert field.blank is True

    def test_user_foreign_key_exists(self):
        """Test user ForeignKey uses CASCADE."""
        field = EmailLog._meta.get_field("user")
        assert field.remote_field.on_delete == models.CASCADE
        assert field.null is False

    def test_db_table(self):
        """Test database table name."""
        assert EmailLog._meta.db_table == "owasp_email_logs"


class TestMigration0077:
    """Test migration 0077 rollback guard and data backfill."""

    def test_prevent_rollback_raises_when_orphaned_logs_exist(self):
        """Test rollback guard raises RuntimeError when orphaned logs exist."""
        mock_apps = MagicMock()
        mock_email_log = MagicMock()
        mock_apps.get_model.return_value = mock_email_log
        mock_email_log.objects.filter.return_value.count.return_value = 5

        with pytest.raises(RuntimeError, match="5 EmailLog rows have no snapshot_subscription"):
            migration_0077.prevent_orphaned_email_logs_rollback(mock_apps, None)

        mock_apps.get_model.assert_called_once_with("owasp", "EmailLog")
        mock_email_log.objects.filter.assert_called_once_with(snapshot_subscription__isnull=True)

    def test_prevent_rollback_succeeds_when_no_orphaned_logs(self):
        """Test rollback guard completes silently when no orphaned logs exist."""
        mock_apps = MagicMock()
        mock_email_log = MagicMock()
        mock_apps.get_model.return_value = mock_email_log
        mock_email_log.objects.filter.return_value.count.return_value = 0

        migration_0077.prevent_orphaned_email_logs_rollback(mock_apps, None)

        mock_email_log.objects.filter.assert_called_once_with(snapshot_subscription__isnull=True)

    def test_populate_email_log_users(self):
        """Test data migration populates user_id from snapshot_subscription."""
        mock_apps = MagicMock()
        mock_email_log = MagicMock()
        mock_sub = MagicMock()

        def get_model(_app_label, model_name):
            if model_name == "EmailLog":
                return mock_email_log
            return mock_sub

        mock_apps.get_model.side_effect = get_model
        mock_sub.objects.values_list.return_value = [(10, 42)]

        log = MagicMock()
        log.snapshot_subscription_id = 10
        mock_email_log.objects.all.return_value.iterator.return_value = [log]

        migration_0077.populate_email_log_users(mock_apps, None)

        assert log.user_id == 42
        mock_email_log.objects.bulk_update.assert_called_once_with([log], ["user"])
