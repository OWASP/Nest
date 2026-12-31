import pytest

from apps.slack.common.handlers.users import get_blocks
from apps.slack.common.presentation import EntityPresentation

from .conftest import pagination_cases


@pytest.fixture
def mock_users_data():
    return {
        "hits": [
            {
                "idx_name": "John Doe",
                "idx_login": "johndoe",
                "idx_url": "https://github.com/johndoe",
                "idx_bio": "A passionate developer changing the world.",
                "idx_location": "San Francisco",
                "idx_company": "OWASP",
                "idx_followers_count": 100,
                "idx_following_count": 50,
                "idx_public_repositories_count": 10,
            }
        ],
        "nbPages": 3,
    }


class TestGetUsersBlocks:
    def test_get_blocks_no_results(self, mocker):
        """Tests that a "No users found" message is returned when search results are empty."""
        mock_get_users = mocker.patch("apps.github.index.search.user.get_users")
        mock_get_users.return_value = {"hits": [], "nbPages": 0}
        blocks = get_blocks(search_query="nonexistent")
        assert len(blocks) == 1
        assert "No users found for `nonexistent`" in blocks[0]["text"]["text"]

    def test_get_blocks_with_results(self, mocker, mock_users_data):
        """Tests the happy path, ensuring user data is formatted correctly into blocks."""
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_users_data)
        blocks = get_blocks(search_query="john")
        user_block_text = blocks[1]["text"]["text"]

        assert "OWASP users that I found" in blocks[0]["text"]["text"]
        assert "1. <https://github.com/johndoe|*John Doe*>" in user_block_text
        assert "Company: OWASP" in user_block_text
        assert "Location: San Francisco" in user_block_text
        assert "Followers: 100" in user_block_text
        assert "A passionate developer" in user_block_text

    @pytest.mark.parametrize(
        ("include_pagination", "should_call_pagination"),
        [
            (True, True),
            (False, False),
        ],
    )
    def test_get_blocks_pagination_logic(
        self, mocker, mock_users_data, include_pagination, should_call_pagination
    ):
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_users_data)
        mock_get_pagination = mocker.patch(
            "apps.slack.common.handlers.users.get_pagination_buttons"
        )
        presentation = EntityPresentation(include_pagination=include_pagination)
        get_blocks(presentation=presentation)
        if should_call_pagination:
            mock_get_pagination.assert_called_once_with("users", 1, 3)
        else:
            mock_get_pagination.assert_not_called()

    def test_get_blocks_without_metadata(self, mocker):
        """Test users without metadata fields."""
        mock_data = {
            "hits": [
                {
                    "idx_name": "Jane Doe",
                    "idx_login": "janedoe",
                    "idx_url": "https://github.com/janedoe",
                    "idx_bio": "",
                    "idx_location": "",
                    "idx_company": "",
                    "idx_followers_count": 0,
                    "idx_following_count": 0,
                    "idx_public_repositories_count": 0,
                }
            ],
            "nbPages": 1,
        }
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_data)
        presentation = EntityPresentation(include_metadata=False)

        blocks = get_blocks(presentation=presentation)

        user_block_text = blocks[1]["text"]["text"]
        assert "Company:" not in user_block_text
        assert "Location:" not in user_block_text
        assert "Followers:" not in user_block_text

    def test_get_blocks_with_empty_metadata_fields(self, mocker):
        """Test users with empty metadata fields."""
        mock_data = {
            "hits": [
                {
                    "idx_name": "User NoMeta",
                    "idx_login": "user_nometa",
                    "idx_url": "https://github.com/user_nometa",
                    "idx_bio": "",
                    "idx_location": "",
                    "idx_company": "",
                    "idx_followers_count": 0,
                    "idx_following_count": 0,
                    "idx_public_repositories_count": 0,
                }
            ],
            "nbPages": 1,
        }
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_data)
        presentation = EntityPresentation(include_metadata=True)

        blocks = get_blocks(presentation=presentation)

        user_block_text = blocks[1]["text"]["text"]
        assert "Company:" not in user_block_text
        assert "Location:" not in user_block_text
        assert "Followers:" not in user_block_text

    def test_get_blocks_with_none_metadata_fields(self, mocker):
        """Test users with nullable metadata fields."""
        mock_data = {
            "hits": [
                {
                    "idx_name": "User NoMeta",
                    "idx_login": "user_nometa",
                    "idx_url": "https://github.com/user_nometa",
                    "idx_bio": None,
                    "idx_location": None,
                    "idx_company": None,
                    "idx_followers_count": 0,
                    "idx_following_count": 0,
                    "idx_public_repositories_count": 0,
                }
            ],
            "nbPages": 1,
        }
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_data)

        blocks = get_blocks()

        user_block_text = blocks[1]["text"]["text"]
        assert "Company:" not in user_block_text
        assert "Location:" not in user_block_text

    def test_get_blocks_with_no_name_uses_login(self, mocker):
        """Test users with no name field uses login instead."""
        mock_data = {
            "hits": [
                {
                    "idx_login": "testuser",
                    "idx_url": "https://github.com/testuser",
                    "idx_bio": "Test bio",
                    "idx_location": "Test City",
                    "idx_company": "Test Corp",
                    "idx_followers_count": 50,
                    "idx_following_count": 25,
                    "idx_public_repositories_count": 5,
                }
            ],
            "nbPages": 1,
        }
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_data)

        blocks = get_blocks()

        user_block_text = blocks[1]["text"]["text"]
        assert "testuser" in user_block_text

    def test_get_blocks_with_include_feedback(self, mocker, mock_users_data):
        """Test that feedback block is included when include_feedback is enabled."""
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_users_data)
        presentation = EntityPresentation(include_feedback=True)

        blocks = get_blocks(presentation=presentation)

        assert any("Extended search over OWASP community users" in str(block) for block in blocks)

    @pytest.mark.parametrize("pagination_case", pagination_cases("users"))
    def test_get_blocks_pagination(self, mocker, mock_users_data, pagination_case, action_buttons):
        """Keep every result page reachable without offering a page past the end."""
        total_pages, page, expected_buttons = pagination_case
        mock_users_data["nbPages"] = total_pages
        get_users = mocker.patch(
            "apps.github.index.search.user.get_users", return_value=mock_users_data
        )
        presentation = EntityPresentation(include_pagination=True, include_feedback=False)

        blocks = get_blocks(page=page, presentation=presentation)

        get_users.assert_called_once_with("", attributes=mocker.ANY, limit=10, page=page)
        assert action_buttons(blocks) == expected_buttons

    def test_get_blocks_no_search_query(self, mocker, mock_users_data):
        """Test get_blocks without search query."""
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_users_data)

        blocks = get_blocks(search_query="")

        assert "OWASP users:" in blocks[0]["text"]["text"]
        assert "John Doe" in blocks[1]["text"]["text"]

    def test_get_blocks_no_results_no_search_query(self, mocker):
        """Test get_blocks with no results and no search query."""
        mocker.patch(
            "apps.github.index.search.user.get_users",
            return_value={"hits": [], "nbPages": 0},
        )

        blocks = get_blocks(search_query="")

        assert len(blocks) == 1
        assert "No users found" in blocks[0]["text"]["text"]

    def test_get_blocks_pagination_single_page(self, mocker):
        """Test that no pagination buttons are added when there is only one page."""
        mock_data = {
            "hits": [
                {
                    "idx_name": "User",
                    "idx_login": "testuser",
                    "idx_url": "https://github.com/testuser",
                    "idx_bio": "Bio",
                    "idx_location": "",
                    "idx_company": "",
                    "idx_followers_count": 0,
                    "idx_following_count": 0,
                    "idx_public_repositories_count": 0,
                }
            ],
            "nbPages": 1,
        }
        mocker.patch("apps.github.index.search.user.get_users", return_value=mock_data)
        presentation = EntityPresentation(include_feedback=False, include_pagination=True)

        blocks = get_blocks(page=1, presentation=presentation)

        assert not any(block.get("type") == "actions" for block in blocks)
