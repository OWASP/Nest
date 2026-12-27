import json
from datetime import datetime
from http import HTTPStatus
from unittest.mock import MagicMock, patch

import pytest

from apps.api.rest.v0.member import MemberDetail, get_member, list_members


class TestMemberSchema:
    """Unit tests for MemberDetail schema. No client or DB required."""

    def test_user_schema(self) -> None:
        created_at = "2024-12-30T00:00:00Z"
        updated_at = "2024-12-30T00:00:00Z"

        member_data = {
            "avatar_url": "https://github.com/images/johndoe.png",
            "bio": "Developer advocate",
            "company": "GitHub",
            "created_at": created_at,
            "email": "john@example.com",
            "followers_count": 10,
            "following_count": 5,
            "location": "San Francisco",
            "login": "johndoe",
            "name": "John Doe",
            "public_repositories_count": 3,
            "title": "Senior Engineer",
            "twitter_username": "johndoe",
            "updated_at": updated_at,
            "url": "https://github.com/johndoe",
        }
        member = MemberDetail(**member_data)

        assert member.avatar_url == member_data["avatar_url"]
        assert member.bio == member_data["bio"]
        assert member.company == member_data["company"]
        assert member.created_at == datetime.fromisoformat(created_at)
        assert member.followers_count == member_data["followers_count"]
        assert member.following_count == member_data["following_count"]
        assert member.location == member_data["location"]
        assert member.login == member_data["login"]
        assert member.name == member_data["name"]
        assert member.public_repositories_count == member_data["public_repositories_count"]
        assert member.title == member_data["title"]
        assert member.twitter_username == member_data["twitter_username"]
        assert member.updated_at == datetime.fromisoformat(updated_at)
        assert member.url == member_data["url"]

        assert not hasattr(member, "email")


class TestListMembers:
    """Unit tests for list_members endpoint. No client or DB required."""

    @patch("apps.api.rest.v0.member.UserModel")
    def test_list_members_no_ordering(self, mock_user_model: MagicMock) -> None:
        """Test listing members without ordering applies default '-created_at'."""
        mock_request = MagicMock()
        mock_filters = MagicMock()
        mock_ordered_queryset = MagicMock()
        mock_filtered_queryset = MagicMock()
        mock_user_model.objects.filter.return_value.order_by.return_value = mock_ordered_queryset
        mock_filters.filter.return_value = mock_filtered_queryset

        result = list_members(mock_request, mock_filters, ordering=None)

        mock_user_model.objects.filter.assert_called_once_with(has_public_member_page=True)
        mock_user_model.objects.filter.return_value.order_by.assert_called_once_with("-created_at")
        mock_filters.filter.assert_called_once_with(mock_ordered_queryset)
        assert result == mock_filtered_queryset

    @pytest.mark.parametrize(
        "ordering",
        [
            "created_at",
            "-created_at",
            "updated_at",
            "-updated_at",
            "name",
            "-name",
            "login",
            "-login",
        ],
    )
    @patch("apps.api.rest.v0.member.UserModel")
    def test_list_members_with_ordering(self, mock_user_model: MagicMock, ordering: str) -> None:
        """Test listing members with all allowed ordering parameters."""
        mock_request = MagicMock()
        mock_filters = MagicMock()
        mock_ordered_queryset = MagicMock()
        mock_filtered_queryset = MagicMock()
        mock_user_model.objects.filter.return_value.order_by.return_value = mock_ordered_queryset
        mock_filters.filter.return_value = mock_filtered_queryset

        result = list_members(mock_request, mock_filters, ordering=ordering)

        mock_user_model.objects.filter.assert_called_once_with(has_public_member_page=True)
        mock_user_model.objects.filter.return_value.order_by.assert_called_once_with(ordering)
        mock_filters.filter.assert_called_once_with(mock_ordered_queryset)
        assert result == mock_filtered_queryset


class TestGetMember:
    """Unit tests for get_member endpoint. No client or DB required."""

    @patch("apps.api.rest.v0.member.UserModel")
    def test_get_member_success(self, mock_user_model: MagicMock) -> None:
        """Test getting a member when found."""
        mock_request = MagicMock()
        mock_member = MagicMock()
        mock_user_model.objects.filter.return_value.first.return_value = mock_member

        result = get_member(mock_request, "johndoe")

        mock_user_model.objects.filter.assert_called_once_with(
            has_public_member_page=True, login__iexact="johndoe"
        )
        assert result == mock_member

    @patch("apps.api.rest.v0.member.UserModel")
    def test_get_member_not_found_when_has_public_member_page_false(
        self, mock_user_model: MagicMock
    ) -> None:
        """Test getting an opted-out member returns the same 404 as a nonexistent one."""
        mock_request = MagicMock()
        mock_user_model.objects.filter.return_value.first.return_value = None

        result = get_member(mock_request, "johndoe")

        mock_user_model.objects.filter.assert_called_once_with(
            has_public_member_page=True, login__iexact="johndoe"
        )
        assert result.status_code == HTTPStatus.NOT_FOUND
        assert json.loads(result.content) == {"message": "Member not found"}

    @patch("apps.api.rest.v0.member.UserModel")
    def test_get_member_not_found(self, mock_user_model: MagicMock) -> None:
        """Test getting a member when not found."""
        mock_request = MagicMock()
        mock_user_model.objects.filter.return_value.first.return_value = None

        result = get_member(mock_request, "nonexistent")

        assert result.status_code == HTTPStatus.NOT_FOUND
