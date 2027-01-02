from unittest.mock import MagicMock

from django.db.models import Q

from apps.owasp.models.managers.chapter import ActiveChapterManager
from apps.owasp.models.managers.committee import ActiveCommitteeManager
from apps.owasp.models.managers.project import ActiveProjectManager


class TestActiveChapterManager:
    """Test ActiveChapterManager."""

    def test_get_queryset(self, mocker):
        """Test get_queryset filters for active chapters."""
        mock_qs = MagicMock()
        mocker.patch("django.db.models.Manager.get_queryset", return_value=mock_qs)
        manager = ActiveChapterManager()
        manager.model = MagicMock()
        result = manager.get_queryset()
        mock_qs.filter.assert_called_with(is_active=True)
        assert result == mock_qs.filter.return_value

    def test_needing_enrichment(self):
        """Select chapters missing either a summary or coordinates."""
        manager = ActiveChapterManager()
        mock_qs = MagicMock()
        manager.get_queryset = MagicMock(return_value=mock_qs)

        result = manager.needing_enrichment
        manager.get_queryset.assert_called_once()
        mock_qs.filter.assert_called_once_with(
            Q(summary="") | Q(latitude__isnull=True) | Q(longitude__isnull=True)
        )
        assert result == mock_qs.filter.return_value


class TestActiveCommitteeManager:
    """Test ActiveCommitteeManager."""

    def test_get_queryset(self, mocker):
        """Test get_queryset logic."""
        mock_qs = MagicMock()
        mocker.patch("django.db.models.Manager.get_queryset", return_value=mock_qs)

        manager = ActiveCommitteeManager()

        result = manager.get_queryset()

        mock_qs.filter.assert_called_with(is_active=True)
        assert result == mock_qs.filter.return_value

    def test_without_summary(self):
        """Test without_summary property."""
        manager = ActiveCommitteeManager()
        mock_qs = MagicMock()
        manager.get_queryset = MagicMock(return_value=mock_qs)

        result = manager.without_summary

        manager.get_queryset.assert_called_once()
        mock_qs.filter.assert_called_with(summary="")
        assert result == mock_qs.filter.return_value


class TestActiveProjectManager:
    """Test ActiveProjectManager."""

    def test_get_queryset(self, mocker):
        """Test get_queryset logic."""
        mock_qs = MagicMock()
        mocker.patch("django.db.models.Manager.get_queryset", return_value=mock_qs)

        manager = ActiveProjectManager()

        result = manager.get_queryset()

        mock_qs.filter.assert_called_with(is_active=True)
        assert result == mock_qs.filter.return_value

    def test_without_summary(self):
        """Test without_summary property."""
        manager = ActiveProjectManager()
        mock_qs = MagicMock()
        manager.get_queryset = MagicMock(return_value=mock_qs)

        result = manager.without_summary

        manager.get_queryset.assert_called_once()
        mock_qs.filter.assert_called_with(summary="")
        assert result == mock_qs.filter.return_value
