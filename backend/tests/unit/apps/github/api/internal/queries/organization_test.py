"""Test cases for OrganizationQuery."""

from unittest.mock import Mock, patch

import pytest

from apps.github.api.internal.queries.organization import OrganizationQuery
from apps.github.models.organization import Organization


class TestOrganizationQuery:
    """Test cases for OrganizationQuery class."""

    @pytest.fixture
    def mock_organization(self):
        """Mock Organization instance."""
        org = Mock(spec=Organization)
        org.id = 1
        org.login = "owasp"
        return org

    @patch("apps.github.models.organization.Organization.objects.filter")
    def test_organization_found(self, mock_filter, mock_organization):
        """Test fetching organization when it exists."""
        mock_filter.return_value.order_by.return_value.first.return_value = mock_organization

        result = OrganizationQuery().organization(login="owasp")

        assert result == mock_organization
        mock_filter.assert_called_once_with(
            is_owasp_related_organization=True,
            login__iexact="owasp",
        )
        mock_filter.return_value.order_by.assert_called_once_with("id")
        mock_filter.return_value.order_by.return_value.first.assert_called_once_with()

    @patch("apps.github.models.organization.Organization.objects.filter")
    def test_organization_not_found(self, mock_filter):
        """Test fetching organization when it doesn't exist."""
        mock_filter.return_value.order_by.return_value.first.return_value = None

        result = OrganizationQuery().organization(login="nonexistent")

        assert result is None
        mock_filter.assert_called_once_with(
            is_owasp_related_organization=True,
            login__iexact="nonexistent",
        )
        mock_filter.return_value.order_by.assert_called_once_with("id")
        mock_filter.return_value.order_by.return_value.first.assert_called_once_with()

    @patch("apps.github.models.organization.Organization.objects.filter")
    def test_organization_with_different_login(self, mock_filter, mock_organization):
        """Test fetching organization with different login."""
        mock_filter.return_value.order_by.return_value.first.return_value = mock_organization

        result = OrganizationQuery().organization(login="test-org")

        assert result == mock_organization
        mock_filter.assert_called_once_with(
            is_owasp_related_organization=True,
            login__iexact="test-org",
        )
        mock_filter.return_value.order_by.assert_called_once_with("id")
        mock_filter.return_value.order_by.return_value.first.assert_called_once_with()
