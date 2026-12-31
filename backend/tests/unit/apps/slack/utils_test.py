import time
from unittest.mock import Mock
from urllib.parse import urljoin

import pytest
import yaml
from django.core.cache import cache
from lxml.etree import ParserError
from requests.exceptions import RequestException

from apps.common.constants import OWASP_NEWS_URL
from apps.slack.utils import (
    escape,
    format_links_for_slack,
    get_gsoc_projects,
    get_news_data,
    get_staff_data,
    get_text,
    strip_markdown,
)
from apps.slack.utils.content import STAFF_YAML_URL

MOCK_GSOC_PROJECTS = {
    "2023": [
        {"idx_name": "Project1_2023", "idx_url": "https://example.com/proj1"},
        {"idx_name": "Project2_2023", "idx_url": "https://example.com/proj2"},
    ],
    "2024": [
        {"idx_name": "Project1_2024", "idx_url": "https://example.com/proj3"},
        {"idx_name": "Project2_2024", "idx_url": "https://example.com/proj4"},
    ],
}

MOCK_HTML_CONTENT = """
<html>
    <body>
        <h2><a href="/news1">News Title 1</a></h2>
        <p class="author">Author 1</p>
        <h2><a href="/news2">News Title 2</a></h2>
        <p class="author">Author 2</p>
        <h2><a href="/news3">News Title 3</a></h2>
        <p class="author">Author 3</p>
    </body>
</html>
"""

MOCK_STAFF_YAML = """
- name: John Doe
  title: Developer
  email: john@example.com
- name: Alice Smith
  title: Manager
  email: alice@example.com
- name: Bob Wilson
  title: Director
  email: bob@example.com
"""


class TestStripMarkdown:
    @pytest.mark.parametrize(
        ("input_text", "expected_output"),
        [
            (
                "Check out <https://owasp.org/supporters/list|current sponsors list>.",
                "Check out current sponsors list (https://owasp.org/supporters/list).",
            ),
            (
                "Visit <https://example.com|Example> for more details.",
                "Visit Example (https://example.com) for more details.",
            ),
            (
                "This is a *bold* text with a <https://example.com|link>.",
                "This is a bold text with a link (https://example.com).",
            ),
            (
                "No links here, just plain text.",
                "No links here, just plain text.",
            ),
            (
                "Multiple links: <https://example.com|First> and <https://example.org|Second>.",
                "Multiple links: First (https://example.com) and Second (https://example.org).",
            ),
            (
                "This is _italic_ text.",
                "This is italic text.",
            ),
            (
                "This is ~strikethrough~ text.",
                "This is strikethrough text.",
            ),
            (
                "This is `code` text.",
                "This is code text.",
            ),
            (
                "Mix *bold*, _italic_, ~strike~ and `code`.",
                "Mix bold, italic, strike and code.",
            ),
            (
                "Keep snake_case and a <https://example.com/a_b_c|link> intact.",
                "Keep snake_case and a link (https://example.com/a_b_c) intact.",
            ),
            (
                "See <https://example.com/_docs_/intro|guide> here.",
                "See guide (https://example.com/_docs_/intro) here.",
            ),
            (
                "This is **bold** text.",
                "This is bold text.",
            ),
            (
                "This is ***very bold*** text.",
                "This is very bold text.",
            ),
            (
                "`/gsoc a _b_ c`",
                "/gsoc a _b_ c",
            ),
            (
                "_*bold*_",
                "bold",
            ),
            (
                "*first\nsecond*",
                "first\nsecond",
            ),
            (
                '"*bold*"',
                '"bold"',
            ),
            (
                "*a* *b*",
                "a b",
            ),
            (
                "<https://example.com?q=(_draft_)|guide>",
                "guide (https://example.com?q=(_draft_))",
            ),
            (
                "https://example.com/(~draft~)/intro",
                "https://example.com/(~draft~)/intro",
            ),
            (
                "*bold*\r\nnext",
                "bold\r\nnext",
            ),
            (
                "*first\r\nsecond*",
                "first\r\nsecond",
            ),
            (
                "*see https://example.com*",
                "see https://example.com",
            ),
            (
                "[*bold*]",
                "[bold]",
            ),
            (
                "*bold*`x`",
                "boldx",
            ),
            (
                "https://example.com/`x`",
                "https://example.com/x",
            ),
            (
                "https://example.com,*bold*",
                "https://example.com,bold",
            ),
            (
                "https://example.com*bold*",
                "https://example.combold",
            ),
            (
                "*bold*_italic_",
                "bolditalic",
            ),
            (
                "*a*/*b*",
                "a/b",
            ),
            (
                "*a*-*b*",
                "a-b",
            ),
            (
                "*a*+*b*",
                "a+b",
            ),
            (
                "*a*|*b*",
                "a|b",
            ),
        ],
    )
    def test_process_mrkdwn(self, input_text, expected_output):
        """Test the _process_mrkdwn function."""
        assert strip_markdown(input_text) == expected_output

    def test_deeply_nested_markers_do_not_raise_recursion_error(self):
        """Adversarially deep nesting should not crash the conversion.

        Beyond the nesting-depth cap (50 pairs), remaining markers are
        intentionally left as literal text rather than fully stripped,
        since real formatting is never nested anywhere close to this deep.
        """
        text = ("*" * 2000) + "x" + ("*" * 2000)
        result = strip_markdown(text)
        assert result == ("*" * 1950) + "x" + ("*" * 1950)

    def test_moderately_nested_markers_fully_strip(self):
        """Nesting within the depth cap still fully resolves."""
        text = ("*" * 20) + "x" + ("*" * 20)
        assert strip_markdown(text) == "x"

    def test_placeholder_like_literal_text_is_preserved(self):
        """Literal bytes resembling an internal placeholder must survive untouched."""
        text = "weird \x0005\x00 text with *bold*"
        assert strip_markdown(text) == "weird \x0005\x00 text with bold"

    def test_marker_glued_to_decomposed_accented_word_is_preserved(self):
        """A combining mark attaches to its base letter, not a span boundary."""
        text = "cafe\u0301*bold*"  # NFD "café" (e + combining acute) glued to a marker
        assert strip_markdown(text) == text

    def test_many_unmatched_openers_do_not_scan_quadratically(self):
        """A long run of unclosed markers should not scale quadratically with input size."""
        small = "*a " * 500
        large = "*a " * 4000  # 8x the input

        start = time.perf_counter()
        strip_markdown(small)
        small_duration = time.perf_counter() - start

        start = time.perf_counter()
        strip_markdown(large)
        large_duration = time.perf_counter() - start

        # Quadratic scaling would make this roughly (8x)^2 = 64x slower. A much
        # looser bound catches that regression without an absolute wall-clock
        # threshold that could flake under CI load.
        assert large_duration < max(small_duration * 20, 0.5)

    def test_url_with_marker_suffix_does_not_scan_quadratically(self):
        """Trimming a long formatting-marker run glued onto a URL should stay linear."""
        small = "https://example.com/" + "*" * 2000
        large = "https://example.com/" + "*" * 16000  # 8x the input

        start = time.perf_counter()
        strip_markdown(small)
        small_duration = time.perf_counter() - start

        start = time.perf_counter()
        strip_markdown(large)
        large_duration = time.perf_counter() - start

        assert large_duration < max(small_duration * 20, 0.5)

    def test_many_placeholders_restore_without_quadratic_scans(self):
        """Restoring many protected code spans should stay linear in input size."""
        small = " ".join(["`x`"] * 2000)
        large = " ".join(["`x`"] * 16000)  # 8x the input

        start = time.perf_counter()
        strip_markdown(small)
        small_duration = time.perf_counter() - start

        start = time.perf_counter()
        strip_markdown(large)
        large_duration = time.perf_counter() - start

        assert large_duration < max(small_duration * 20, 0.5)


class TestFormatLinksForSlack:
    @pytest.mark.parametrize(
        ("input_text", "expected_output"),
        [
            ("Check [link](https://example.com)", "Check <https://example.com|link>"),
            ("", ""),
            (None, None),
        ],
    )
    def test_format_links_for_slack(self, input_text, expected_output):
        """Test format_links_for_slack with various inputs including empty text."""
        assert format_links_for_slack(input_text) == expected_output


class TestGetText:
    @pytest.mark.parametrize(
        ("input_blocks", "expected_output"),
        [
            (
                [{"type": "section", "text": {"type": "mrkdwn", "text": "Hello world"}}],
                "Hello world",
            ),
            (
                [{"type": "section", "text": {"type": "plain_text", "text": "Plain section"}}],
                "Plain section",
            ),
            (
                [
                    {
                        "type": "context",
                        "elements": [
                            {
                                "type": "mrkdwn",
                                "text": "This is a context block :smile: with a link here <https://example.com|link>",
                            }
                        ],
                    }
                ],
                "This is a context block :smile: with a link here link (https://example.com)",
            ),
            ([{"type": "divider"}], "---"),
            (
                [
                    {"type": "section", "text": {"type": "mrkdwn", "text": "*Bold* text"}},
                    {"type": "divider"},
                    {"type": "context", "elements": [{"type": "mrkdwn", "text": "Context text"}]},
                ],
                "Bold text\n---\nContext text",
            ),
            (
                [
                    {
                        "type": "actions",
                        "elements": [
                            {"type": "button", "text": {"text": "Click me", "type": "plain_text"}}
                        ],
                    }
                ],
                "Click me",
            ),
            (
                [
                    {
                        "type": "actions",
                        "elements": [
                            {"type": "button", "text": {"text": "Button 1", "type": "plain_text"}},
                            {"type": "button", "text": {"text": "Button 2", "type": "plain_text"}},
                            {"type": "overflow", "options": []},
                        ],
                    }
                ],
                "Button 1\nButton 2",
            ),
            (
                [
                    {
                        "type": "header",
                        "text": {"type": "plain_text", "text": "Header text"},
                    }
                ],
                "Header text",
            ),
            (
                [
                    {
                        "type": "header",
                        "text": {"type": "mrkdwn", "text": "Markdown header"},
                    }
                ],
                "",
            ),
            (
                [
                    {
                        "type": "header",
                    }
                ],
                "",
            ),
            (
                [
                    {
                        "type": "image",
                        "image_url": "https://example.com/image.jpg",
                        "alt_text": "Example",
                    }
                ],
                "Image: https://example.com/image.jpg",
            ),
            (
                [
                    {
                        "type": "section",
                        "fields": [
                            {"type": "mrkdwn", "text": "Field 1"},
                            {"type": "mrkdwn", "text": "Field 2"},
                        ],
                    }
                ],
                "Field 1\nField 2",
            ),
            (
                [{"type": "unknown_block_type", "data": "something"}],
                "",
            ),
        ],
    )
    def test_blocks_to_text(self, input_blocks, expected_output):
        """Test the blocks_to_text function."""
        assert get_text(input_blocks) == expected_output


class TestEscape:
    @pytest.mark.parametrize(
        ("input_content", "expected_output"),
        [
            ("<script>alert('XSS')</script>", "&lt;script&gt;alert('XSS')&lt;/script&gt;"),
            ("Hello, World!", "Hello, World!"),
            (
                "<b>Bold</b> & <i>Italic</i>",
                "&lt;b&gt;Bold&lt;/b&gt; &amp; &lt;i&gt;Italic&lt;/i&gt;",
            ),
        ],
    )
    def test_escape(self, input_content, expected_output):
        """Test the escape function."""
        assert escape(input_content) == expected_output


class TestGetGsocProjects:
    def test_get_gsoc_projects(self, monkeypatch):
        """Test getting GSoC projects with mocked data."""
        mock_get_projects = Mock()
        mock_get_projects.return_value = {"hits": MOCK_GSOC_PROJECTS["2023"]}

        monkeypatch.setattr("apps.owasp.index.search.project.get_projects", mock_get_projects)
        get_gsoc_projects.cache_clear()

        result = get_gsoc_projects("2023")
        length = 2
        assert len(result) == length
        assert result[0]["idx_name"] == "Project1_2023"
        assert result[1]["idx_url"] == "https://example.com/proj2"

        mock_get_projects.assert_called_once_with(
            attributes=["idx_name", "idx_url"],
            query="gsoc2023",
            searchable_attributes=[
                "idx_custom_tags",
                "idx_languages",
                "idx_tags",
                "idx_topics",
            ],
        )

        result2 = get_gsoc_projects("2023")
        assert mock_get_projects.call_count == 1
        assert result == result2


class TestGetNewsData:
    def setup_method(self):
        """Clear Django cache before each news test."""
        cache.clear()

    def test_get_news_data(self, monkeypatch):
        """Test getting news data with mocked response."""
        mock_response = Mock()
        mock_response.content = MOCK_HTML_CONTENT.encode()
        mock_response.raise_for_status = Mock()

        mock_get = Mock(return_value=mock_response)

        monkeypatch.setattr("requests.get", mock_get)

        result = get_news_data()
        length = 3
        assert len(result) == length
        assert result[0]["title"] == "News Title 1"
        assert result[0]["author"] == "Author 1"
        assert result[0]["url"] == urljoin(OWASP_NEWS_URL, "/news1")

        length = 2
        result_limited = get_news_data(limit=2)
        assert len(result_limited) == length

        mock_get.assert_called_with(OWASP_NEWS_URL, timeout=30)
        result2 = get_news_data()
        assert mock_get.call_count == length
        assert result == result2

    def test_get_news_data_with_missing_anchor(self, monkeypatch):
        """Test getting news data when h2 tags don't have anchors."""
        mock_html = """
        <html>
            <body>
                <h2>Title without anchor</h2>
                <p class="author">Author 1</p>
                <h2><a href="/news2">Title with anchor</a></h2>
                <p class="author">Author 2</p>
            </body>
        </html>
        """
        mock_response = Mock()
        mock_response.content = mock_html.encode()
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)

        monkeypatch.setattr("requests.get", mock_get)

        result = get_news_data()

        assert len(result) == 1
        assert result[0]["title"] == "Title with anchor"

    @pytest.mark.parametrize("limit", [0, -1])
    def test_get_news_data_rejects_non_positive_limit(self, limit, monkeypatch):
        """Test get_news_data returns [] for non-positive limits without fetching."""
        mock_get = Mock()
        monkeypatch.setattr("requests.get", mock_get)

        assert get_news_data(limit=limit) == []
        mock_get.assert_not_called()

    def test_get_news_data_request_exception(self, monkeypatch):
        """Test get_news_data returns [] on request failures and does not cache them."""
        mock_get = Mock(side_effect=RequestException("Network error"))
        monkeypatch.setattr("requests.get", mock_get)

        assert get_news_data() == []
        assert get_news_data() == []
        assert mock_get.call_count == 2

    def test_get_news_data_empty_response_body(self, monkeypatch):
        """Test get_news_data returns [] for HTTP 200 with an empty body."""
        mock_response = Mock()
        mock_response.content = b""
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)
        monkeypatch.setattr("requests.get", mock_get)

        assert get_news_data() == []
        mock_get.assert_called_once_with(OWASP_NEWS_URL, timeout=30)

    def test_get_news_data_parser_error(self, monkeypatch):
        """Test get_news_data returns [] when HTML parsing fails."""
        mock_response = Mock()
        mock_response.content = b"<html>"
        mock_response.raise_for_status = Mock()
        monkeypatch.setattr("requests.get", Mock(return_value=mock_response))
        monkeypatch.setattr(
            "apps.slack.utils.content.html.fromstring",
            Mock(side_effect=ParserError("bad html")),
        )

        assert get_news_data() == []


class TestGetStaffData:
    def setup_method(self):
        """Clear Django cache before each staff test."""
        cache.clear()

    def test_get_staff_data(self, monkeypatch):
        """Test getting staff data with mocked response."""
        mock_response = Mock()
        mock_response.text = MOCK_STAFF_YAML
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)
        monkeypatch.setattr("requests.get", mock_get)

        length = 3
        result = get_staff_data()
        assert len(result) == length
        assert result[0]["name"] == "Alice Smith"
        assert result[1]["name"] == "Bob Wilson"
        assert result[2]["name"] == "John Doe"

        mock_get.assert_called_once_with(STAFF_YAML_URL, timeout=30)

        result2 = get_staff_data()
        assert mock_get.call_count == 1
        assert result == result2

    def test_get_staff_data_request_exception(self, monkeypatch):
        """Test get_staff_data handles RequestException gracefully without caching None."""
        mock_get = Mock(side_effect=RequestException("Network error"))
        monkeypatch.setattr("requests.get", mock_get)

        assert get_staff_data() is None
        assert get_staff_data() is None
        assert mock_get.call_count == 2

    def test_get_staff_data_yaml_error(self, monkeypatch):
        """Test get_staff_data handles YAML parse errors."""
        mock_response = Mock()
        mock_response.text = "invalid: [\n  - broken"
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)
        monkeypatch.setattr("requests.get", mock_get)

        assert get_staff_data() is None

    def test_get_staff_data_invalid_shape(self, monkeypatch):
        """Test get_staff_data rejects YAML that is not a list of named dicts."""
        mock_response = Mock()
        mock_response.text = yaml.dump({"name": "not a list"})
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)
        monkeypatch.setattr("requests.get", mock_get)

        assert get_staff_data() is None

    def test_get_staff_data_missing_name(self, monkeypatch):
        """Test get_staff_data rejects staff entries without a name."""
        mock_response = Mock()
        mock_response.text = yaml.dump([{"title": "Developer"}])
        mock_response.raise_for_status = Mock()
        mock_get = Mock(return_value=mock_response)
        monkeypatch.setattr("requests.get", mock_get)

        assert get_staff_data() is None
