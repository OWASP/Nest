from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings

from apps.slack.commands.projects import Projects


@pytest.fixture(autouse=True)
def mock_get_absolute_url():
    with patch("apps.common.utils.get_absolute_url") as mock:
        mock.return_value = "https://example.com"
        yield mock


@pytest.fixture(autouse=True)
def mock_active_projects_count():
    with patch("apps.owasp.models.project.Project.active_projects_count") as mock:
        mock.return_value = 100
        yield mock


class TestProjectsHandler:
    @pytest.fixture
    def mock_command(self):
        return {"text": "", "user_id": "U123456"}

    @pytest.fixture
    def mock_client(self):
        client = MagicMock()
        client.conversations_open.return_value = {"channel": {"id": "C123456"}}
        return client

    @pytest.fixture(autouse=True)
    def mock_get_projects(self):
        with patch("apps.owasp.index.search.project.get_projects") as mock:
            mock.return_value = {"hits": [], "nbPages": 1}
            yield mock

    @pytest.mark.parametrize("search_query", ["", "search term"])
    @override_settings(SLACK_COMMANDS_ENABLED=True)
    def test_projects_handler(self, mock_client, mock_command, search_query):
        mock_command["text"] = search_query
        ack = MagicMock()
        Projects().handler(ack=ack, command=mock_command, client=mock_client)

        ack.assert_called_once()
        mock_client.conversations_open.assert_called_once_with(users=mock_command["user_id"])
        assert mock_client.chat_postMessage.call_count == 1

    @override_settings(SLACK_COMMANDS_ENABLED=False)
    def test_projects_handler_when_commands_disabled(self, mock_client, mock_command):
        ack = MagicMock()
        Projects().handler(ack=ack, command=mock_command, client=mock_client)

        ack.assert_called_once()
        mock_client.conversations_open.assert_not_called()
        mock_client.chat_postMessage.assert_not_called()

    @override_settings(SLACK_COMMANDS_ENABLED=True)
    def test_projects_handler_with_results(self, mock_get_projects, mock_client, mock_command):
        test_date = datetime(2024, 1, 1, tzinfo=UTC)
        mock_get_projects.return_value = {
            "hits": [
                {
                    "idx_name": "Test Project",
                    "idx_summary": "Test Summary",
                    "idx_url": "https://example.com",
                    "idx_leaders": ["Leader 1"],
                    "idx_level": "Lab",
                    "idx_contributors_count": 5,
                    "idx_forks_count": 3,
                    "idx_stars_count": 10,
                    "idx_updated_at": test_date.timestamp(),
                }
            ],
            "nbPages": 1,
        }
        ack = MagicMock()
        Projects().handler(ack=ack, command=mock_command, client=mock_client)

        ack.assert_called_once()

        blocks = mock_client.chat_postMessage.call_args[1]["blocks"]
        assert any("Test Project" in str(block) for block in blocks)
        assert any("Test Summary" in str(block) for block in blocks)

    @pytest.mark.parametrize("command_text", ["-h", "--help", " --help "])
    @patch("apps.slack.commands.projects.get_blocks")
    def test_projects_help(self, mock_get_blocks, mock_command, command_text):
        mock_command["text"] = command_text

        blocks = Projects().render_blocks(mock_command)

        mock_get_blocks.assert_not_called()
        assert "/projects [search term]" in blocks[0]["text"]["text"]

    @pytest.mark.parametrize("command_text", ["-s", "--start"])
    @patch("apps.slack.commands.projects.get_blocks")
    def test_projects_start(self, mock_get_blocks, mock_command, command_text):
        mock_command["text"] = command_text

        Projects().render_blocks(mock_command)

        assert mock_get_blocks.call_args.kwargs["search_query"] == ""
