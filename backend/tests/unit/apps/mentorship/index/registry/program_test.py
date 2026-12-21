"""Tests for mentorship program index."""

from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings

from apps.mentorship.index.registry.program import ProgramIndex
from apps.mentorship.models.program import Program


@pytest.fixture
def program_index(mocker):
    """Return an instance of the ProgramIndex."""
    mocker.patch("apps.common.index.IndexBase.__init__", return_value=None)
    return ProgramIndex()


class TestProgramIndex:
    def test_class_attributes(self):
        """Test that the basic class attributes are set correctly."""
        assert ProgramIndex.index_name == "programs"
        assert ProgramIndex.should_index == "is_indexable"
        assert isinstance(ProgramIndex.fields, tuple)
        assert len(ProgramIndex.fields) > 0
        assert isinstance(ProgramIndex.settings, dict)

    def test_get_entities(self, program_index):
        """Test that get_entities returns only published programs."""
        mock_filter_manager = MagicMock()
        mock_filter_manager.filter.return_value = "final_queryset"

        with patch.object(Program, "objects", mock_filter_manager):
            queryset = program_index.get_entities()

            mock_filter_manager.filter.assert_called_once_with(
                status=Program.ProgramStatus.PUBLISHED,
            )
            assert queryset == "final_queryset"

    def test_configure_replicas(self):
        """Test that configure_replicas creates the six sort replicas."""
        mock_client = MagicMock()
        env = settings.ENVIRONMENT.lower()
        expected_replicas = {
            f"{env}_programs_ended_at_asc": ["asc(idx_ended_at)"],
            f"{env}_programs_ended_at_desc": ["desc(idx_ended_at)"],
            f"{env}_programs_name_asc": ["asc(idx_name)"],
            f"{env}_programs_name_desc": ["desc(idx_name)"],
            f"{env}_programs_started_at_asc": ["asc(idx_started_at)"],
            f"{env}_programs_started_at_desc": ["desc(idx_started_at)"],
        }

        with patch("apps.common.index.IndexBase.get_client", return_value=mock_client):
            ProgramIndex.configure_replicas()

        mock_client.set_settings.assert_any_call(
            f"{env}_programs",
            {"replicas": sorted(expected_replicas)},
        )
        for replica_name, ranking in expected_replicas.items():
            mock_client.set_settings.assert_any_call(replica_name, {"ranking": ranking})
        assert mock_client.set_settings.call_count == 1 + len(expected_replicas)
