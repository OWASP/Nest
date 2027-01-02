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
        ],
    )
    def test_process_mrkdwn(self, input_text, expected_output):
        """Test the _process_mrkdwn function."""
        assert strip_markdown(input_text) == expected_output


class _CountingText(str):
    """Count character reads so a test can check the formatter walks the text once."""

    __slots__ = ()

    reads = 0

    def __getitem__(self, index):
        """Count one read per character and return it."""
        if isinstance(index, int):
            type(self).reads += 1
        return super().__getitem__(index)


class TestFormatLinksForSlack:
    @pytest.mark.parametrize(
        ("input_text", "expected_output"),
        [
            ("Check [link](https://example.com)", "Check <https://example.com|link>"),
            ("", ""),
            (None, None),
            (
                "Already Slack: <https://example.com|link>",
                "Already Slack: <https://example.com|link>",
            ),
            (
                "`f(x)` and **bold** stay as they are",
                "`f(x)` and **bold** stay as they are",
            ),
            (
                (
                    "See [the guide](https://example.com/guide) in the list:"
                    "\n- [a](https://example.com/a)"
                ),
                (
                    "See <https://example.com/guide|the guide> in the list:"
                    "\n- <https://example.com/a|a>"
                ),
            ),
            (
                "Parentheses in the label: [see (this)](https://example.com/z)",
                "Parentheses in the label: <https://example.com/z|see (this)>",
            ),
            ("[a](https://e.test/?filter=a|b)", "<https://e.test/?filter=a%7Cb|a>"),
            ("[b](https://e.test/path|part?x=1|2)", "<https://e.test/path%7Cpart?x=1%7C2|b>"),
            ("[a](https://example.com/foo>bar)", "<https://example.com/foo%3Ebar|a>"),
            ("[a](https://example.com/foo<bar)", "<https://example.com/foo%3Cbar|a>"),
        ],
    )
    def test_format_links_for_slack(self, input_text, expected_output):
        """Test format_links_for_slack with various inputs including empty text."""
        assert format_links_for_slack(input_text) == expected_output

    @pytest.mark.parametrize(
        ("input_text", "expected_output"),
        [
            (
                (
                    "See [Function (mathematics)]"
                    "(https://en.wikipedia.org/wiki/Function_(mathematics)) for details."
                ),
                (
                    "See <https://en.wikipedia.org/wiki/Function_(mathematics)"
                    "|Function (mathematics)> for details."
                ),
            ),
            ("[q](https://example.com/x_(y))", "<https://example.com/x_(y)|q>"),
            (
                "[a](https://example.com/a) and [b](https://example.com/b_(c))",
                "<https://example.com/a|a> and <https://example.com/b_(c)|b>",
            ),
            (
                "[nested](https://example.com/a_(b_(c)))",
                "<https://example.com/a_(b_(c))|nested>",
            ),
            (
                "[unclosed](https://example.com/x_(y) stays a link",
                "<https://example.com/x_(y|unclosed> stays a link",
            ),
            (
                "([x](https://e.test/\\(foo)[y](https://e.test/bar))",
                "(<https://e.test/(foo|x><https://e.test/bar|y>)",
            ),
            (
                "[escaped](https://e.test/foo\\)bar)",
                "<https://e.test/foo)bar|escaped>",
            ),
            (
                "[a](https://e.test/x\\\\)[b](https://b.test)",
                "<https://e.test/x\\\\|a><https://b.test|b>",
            ),
            (
                (
                    "[Function_\\(mathematics\\)]"
                    "(https://en.wikipedia.org/wiki/Function_\\(mathematics\\))"
                ),
                ("<https://en.wikipedia.org/wiki/Function_(mathematics)|Function_(mathematics)>"),
            ),
            (
                "[x](https://e.test/\\\\(foo\\\\))",
                "<https://e.test/\\(foo\\)|x>",
            ),
            (
                "[x](https://e.test/\\\\\\(foo\\\\\\))",
                "<https://e.test/\\(foo\\)|x>",
            ),
            (
                "[x](https://e.test/\\\\\\\\(foo\\\\\\\\))",
                "<https://e.test/\\\\(foo\\\\)|x>",
            ),
            ("[space](https://example.com/a b)", "[space](https://example.com/a b)"),
            (
                "[space](https://example.com/a(b) c) and [ok](https://example.com/d)",
                "[space](https://example.com/a(b) c) and <https://example.com/d|ok>",
            ),
            (
                "[unclosed](https://example.com/x_(y) stays a link [ok](https://e.test)",
                "<https://example.com/x_(y|unclosed> stays a link <https://e.test|ok>",
            ),
            (
                "[unclosed](https://example.com/x_(y) stays a link (note)",
                "<https://example.com/x_(y|unclosed> stays a link (note)",
            ),
            (
                "[a](https://x.test/[) [b](https://y.test)",
                "<https://x.test/[|a> <https://y.test|b>",
            ),
            ("[mail](mailto:someone@example.com)", "[mail](mailto:someone@example.com)"),
            ("[bare](https://)", "[bare](https://)"),
            ("[](https://example.com)", "[](https://example.com)"),
            ("[a] (https://example.com)", "[a] (https://example.com)"),
            (
                "[a](https://x.test/[b](https://y.test) c)",
                "[a](https://x.test/[b](https://y.test) c)",
            ),
            ("[x](" * 50, "[x](" * 50),
        ],
    )
    def test_format_links_for_slack_keeps_parentheses_in_urls(self, input_text, expected_output):
        """Test URLs with balanced parentheses keep their full destination."""
        assert format_links_for_slack(input_text) == expected_output

    @pytest.mark.parametrize(
        "text",
        [
            "[" * 8000,
            "[" * 16000,
            "[" * 8000 + "](",
            "[" * 8000 + "]" + "(" * 8000,
            "[x](" * 8000,
        ],
    )
    def test_format_links_for_slack_scans_open_brackets_once(self, text, monkeypatch):
        """Test many open brackets do not make the label scan reread the text."""
        monkeypatch.setattr(_CountingText, "reads", 0)
        format_links_for_slack(_CountingText(text))

        assert _CountingText.reads <= len(text)

    def test_format_links_for_slack_bounds_the_label_search_time(self):
        """Test a line full of brackets does not make the label search quadratic.

        The regex label search this replaced took 0.18 s over 8,000 brackets, 0.71 s over
        16,000 and 2.86 s over 32,000, while the index takes about 4 ms. The bound sits
        far above the index and well below the regex, so a slow runner cannot trip it.
        """
        text = "[" * 32000

        started = time.perf_counter()
        format_links_for_slack(text)
        elapsed = time.perf_counter() - started

        assert elapsed < 1.0

    def test_format_links_for_slack_bounds_the_parenthesis_unescape_time(self):
        """Test a long backslash run without a parenthesis is walked once.

        The regex this replaced retried its quantifier at every position in the run: 0.05 s
        over 4,000 backslashes, 0.21 s over 8,000 and 0.85 s over 16,000, so 32,000 would
        take about 3.4 s. The single pass stays under 2 ms at 16,000. The bound sits far
        above the pass and below the regex, so a slow runner cannot trip it.
        """
        text = "[x](https://e.test/" + "\\" * 32000 + ")"

        started = time.perf_counter()
        result = format_links_for_slack(text)
        elapsed = time.perf_counter() - started

        assert elapsed < 1.0
        assert result == "<https://e.test/" + "\\" * 32000 + "|x>"

    @pytest.mark.parametrize(
        "text",
        [
            "[x](" * 200 + ")",
            "[x](" * 200 + ")" * 200,
            "[x](" * 200 + ") " + "[x](" * 200 + ")",
            "[x](" * 200 + " " + ")" * 200,
            "[x](http://a()" * 200,
        ],
    )
    def test_format_links_for_slack_scans_text_once(self, text, monkeypatch):
        """Test malformed links do not make the formatter rescan the text."""
        monkeypatch.setattr(_CountingText, "reads", 0)
        format_links_for_slack(_CountingText(text))

        assert _CountingText.reads <= len(text)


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
