"""Tests for the board meeting API."""

from datetime import UTC, datetime
from http import HTTPStatus
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from apps.api.rest.v0.board_meeting import (
    BoardMeeting as BoardMeetingSchema,
)
from apps.api.rest.v0.board_meeting import (
    BoardMeetingFilter,
    get_board_meeting,
    list_board_meetings,
)
from apps.api.rest.v0.board_vote import BoardVote as BoardVoteSchema


class TestBoardMeetingFilter:
    """Tests for the BoardMeetingFilter datetime handling."""

    def test_extreme_timezone_offset_is_normalized_to_utc(self):
        """Convert offsets outside PostgreSQL's range to UTC."""
        filters = BoardMeetingFilter(date_lte="8292-12-23T16:24:08.050762+21:14")

        assert filters.date_lte == datetime(8292, 12, 22, 19, 10, 8, 50762, tzinfo=UTC)

    def test_boundary_offset_overflow_is_rejected(self):
        """A boundary datetime that overflows UTC conversion fails validation."""
        with pytest.raises(ValidationError):
            BoardMeetingFilter(date_lte="9999-12-31T23:59:59-14:00")


class TestBoardTypeEnumSchemaNames:
    """Tests that board type enums keep distinct OpenAPI component names (issue #6090)."""

    def test_board_meeting_type_schema_uses_meeting_enum(self):
        """BoardMeeting.type resolves to the meeting-type enum, not a shared ``Type``."""
        schema = BoardMeetingSchema.model_json_schema()

        assert schema["properties"]["type"]["$ref"] == "#/$defs/BoardMeetingType"
        assert schema["$defs"]["BoardMeetingType"]["enum"] == [
            "private",
            "public",
            "special",
            "summit",
        ]
        assert "Type" not in schema["$defs"]

    def test_board_vote_type_schema_uses_vote_enum(self):
        """BoardVote.type resolves to the vote-type enum, not a shared ``Type``."""
        schema = BoardVoteSchema.model_json_schema()

        assert schema["properties"]["type"]["$ref"] == "#/$defs/BoardVoteType"
        assert schema["$defs"]["BoardVoteType"]["enum"] == ["e_vote", "vote"]
        assert "Type" not in schema["$defs"]


class TestListBoardMeetings:
    """Tests for the list_board_meetings endpoint."""

    @patch("apps.api.rest.v0.board_meeting.BoardMeetingModel")
    def test_list_meetings_default_ordering(self, mock_meeting_model):
        """Default ordering is by descending meeting date."""
        mock_request = MagicMock()
        mock_filters = MagicMock()
        mock_queryset = MagicMock()
        mock_meeting_model.objects.order_by.return_value = mock_queryset
        mock_filters.filter.return_value = mock_queryset

        result = list_board_meetings(mock_request, mock_filters, ordering=None)

        mock_meeting_model.objects.order_by.assert_called_once_with("-date", "-id")
        assert result == mock_queryset

    @patch("apps.api.rest.v0.board_meeting.BoardMeetingModel")
    def test_list_meetings_with_ordering(self, mock_meeting_model):
        """Custom ordering value is passed through to the queryset."""
        mock_request = MagicMock()
        mock_filters = MagicMock()
        mock_queryset = MagicMock()
        mock_meeting_model.objects.order_by.return_value = mock_queryset
        mock_filters.filter.return_value = mock_queryset

        result = list_board_meetings(mock_request, mock_filters, ordering="date")

        mock_meeting_model.objects.order_by.assert_called_once_with("date", "-id")
        assert result == mock_queryset

    @patch("apps.api.rest.v0.board_meeting.BoardMeetingModel")
    def test_list_meetings_applies_filters(self, mock_meeting_model):
        """FilterSchema filters the meeting queryset."""
        mock_request = MagicMock()
        mock_filters = BoardMeetingFilter(type="public")
        mock_queryset = MagicMock()
        mock_meeting_model.objects.order_by.return_value = mock_queryset
        mock_queryset.filter.return_value = mock_queryset

        result = list_board_meetings(mock_request, mock_filters, ordering=None)

        mock_queryset.filter.assert_called_once()
        assert dict(mock_queryset.filter.call_args[0][0].children)["type"] == "public"
        assert result == mock_queryset


class TestGetBoardMeeting:
    """Tests for the get_board_meeting endpoint."""

    @patch("apps.api.rest.v0.board_meeting.BoardMeetingModel")
    def test_get_meeting_success(self, mock_meeting_model):
        """Return the matching meeting when found."""
        mock_request = MagicMock()
        mock_meeting = MagicMock()
        mock_select_related = mock_meeting_model.objects.select_related
        mock_prefetched_qs = mock_select_related.return_value.prefetch_related.return_value
        mock_filtered_qs = mock_prefetched_qs.filter.return_value
        mock_filtered_qs.first.return_value = mock_meeting

        result = get_board_meeting(mock_request, 1)

        mock_select_related.assert_called_once_with("board")
        mock_select_related.return_value.prefetch_related.assert_called_once()
        mock_prefetched_qs.filter.assert_called_once_with(id=1)
        assert result == mock_meeting

    @patch("apps.api.rest.v0.board_meeting.BoardMeetingModel")
    def test_get_meeting_not_found(self, mock_meeting_model):
        """Return a 404 error response when the meeting does not exist."""
        mock_request = MagicMock()
        mock_select_related = mock_meeting_model.objects.select_related
        mock_prefetched_qs = mock_select_related.return_value.prefetch_related.return_value
        mock_filtered_qs = mock_prefetched_qs.filter.return_value
        mock_filtered_qs.first.return_value = None

        result = get_board_meeting(mock_request, 999)

        mock_select_related.assert_called_once_with("board")
        mock_select_related.return_value.prefetch_related.assert_called_once()
        mock_prefetched_qs.filter.assert_called_once_with(id=999)
        assert result.status_code == HTTPStatus.NOT_FOUND
