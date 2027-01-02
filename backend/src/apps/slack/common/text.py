"""Dependency-free Slack text formatting helpers."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from html import escape as escape_html
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

NL = "\n"
PREVIEW_LIMIT = 500
# Slack section mrkdwn text max; leave headroom for format_links_for_slack expansion.
SLACK_SECTION_TEXT_LIMIT = 3000
ALERT_SECTION_HEADROOM = 100
ALERT_SECTION_BUDGET = SLACK_SECTION_TEXT_LIMIT - ALERT_SECTION_HEADROOM
SLACK_LINK_PATTERN = re.compile(r"<(https?://[^|]+)\|([^>]+)>")
MARKDOWN_LINK_SCHEMES = ("http://", "https://")


def escape(content: str) -> str:
    """Escape HTML content.

    Args:
        content (str): The HTML content to escape.

    Returns:
        str: The escaped HTML content.

    """
    return escape_html(content, quote=False)


def _unescape_parentheses(text: str) -> str:
    r"""Turn Markdown-escaped parentheses into the literal ones they stand for.

    Markdown writes a literal parenthesis as \( and \). Slack has no such
    escape: it keeps the backslash in the URL, and a browser reads it as a path
    separator. A backslash that is itself escaped stays, so a run of them halves.
    The text is walked once, so a long run costs its own length and no more.

    Args:
        text (str): The text to unescape.

    Returns:
        str: The text with each escaped parenthesis replaced by the parenthesis and
            each pair of backslashes in front of it collapsed into one.

    """
    if "\\" not in text:
        return text

    parts: list[str] = []
    backslashes = 0
    for char in text:
        if char == "\\":
            backslashes += 1
            continue
        if backslashes:
            kept = backslashes // 2 if char in "()" else backslashes
            parts.append("\\" * kept)
        parts.append(char)
        backslashes = 0
    if backslashes:
        parts.append("\\" * backslashes)
    return "".join(parts)


def format_links_for_slack(text: str) -> str:
    """Convert Markdown links to Slack markdown link format.

    Link destinations may contain balanced parentheses. A label ends at the first
    closing bracket after it, which is found by walking the text once.

    Args:
        text (str): The input text that may include Markdown links.

    Returns:
        str: Text with Markdown links converted to Slack markdown links.

    """
    if not text:
        return text

    destinations = _DestinationIndex(text)
    formatted: list[str] = []
    position = 0
    no_close_until = 0
    cursor = 0
    close = text.find("]")

    while (start := text.find("[", cursor)) != -1:
        if close <= start:
            close = text.find("]", start + 1)
        if close == -1:
            break

        destination_start = close + 2
        if close == start + 1 or not text.startswith("(", close + 1):
            cursor = start + 1
            continue

        cursor = destination_start
        if destination_start < no_close_until:
            continue
        if not text.startswith(MARKDOWN_LINK_SCHEMES, destination_start):
            continue

        destination_end, stop = destinations.end(destination_start)
        if destination_end is None:
            no_close_until = stop
            continue

        destination = _unescape_parentheses(text[destination_start:destination_end])
        destination = destination.replace("|", "%7C").replace("<", "%3C").replace(">", "%3E")
        if not destination.partition("://")[2]:
            continue

        formatted.append(text[position:start])
        formatted.append(f"<{destination}|{_unescape_parentheses(text[start + 1 : close])}>")
        position = destination_end + 1
        cursor = position

    formatted.append(text[position:])

    return "".join(formatted)


class _DestinationIndex:
    """Locate where link destinations end in one text without rescanning it.

    Parenthesis depths are counted once, so a destination that never closes is
    recognised by a lookup instead of a walk to the end of the text.

    Args:
        text (str): The text that contains the links.

    """

    def __init__(self, text: str) -> None:
        self._length = len(text)
        self._depths = [0] * (self._length + 1)
        self._closes: dict[int, list[int]] = {}
        self._close_positions: list[int] = []
        self._spaces: list[int] = []

        backslashes = 0
        for index in range(self._length):
            char = text[index]
            depth = self._depths[index]
            if char == "\\":
                backslashes += 1
            else:
                escaped = backslashes % 2 == 1
                backslashes = 0
                if char.isspace():
                    self._spaces.append(index)
                elif not escaped:
                    if char == "(":
                        depth += 1
                    elif char == ")":
                        self._closes.setdefault(depth, []).append(index)
                        self._close_positions.append(index)
                        depth -= 1
            self._depths[index + 1] = depth

    def end(self, start: int) -> tuple[int | None, int]:
        """Return where the destination at start ends and how far the search reached.

        The destination ends at the parenthesis that closes it, so parentheses
        inside the URL stay part of it while they are balanced. A parenthesis
        with an odd number of backslashes in front of it is escaped, stays part of
        the URL, and leaves the depth alone. A destination that is never closed
        ends at the first parenthesis, which is where it ended before; one that
        reaches a space before the parenthesis that would close it is not a link.

        Args:
            start (int): Index of the first character of the destination.

        Returns:
            tuple[int | None, int]: Index of the closing parenthesis and the index
                the search reached, or None and that index when the destination
                has no closing parenthesis to use.

        """
        depth = self._depths[start]
        close = self._first(self._closes.get(depth, ()), start)
        space = self._first(self._spaces, start)

        if close is not None and (space is None or close < space):
            return close, close

        stop = self._length if space is None else space
        first_close = self._first(self._close_positions, start)
        if first_close is not None and first_close >= stop:
            first_close = None
        if stop == self._length:
            return first_close, stop
        if first_close is None or close is not None:
            return None, stop
        return first_close, stop

    @staticmethod
    def _first(positions: Sequence[int], start: int) -> int | None:
        """Return the first of the sorted positions at or after start.

        Args:
            positions (Sequence[int]): The positions to search.
            start (int): The index to search from.

        Returns:
            int | None: The first position, or None when there is none.

        """
        index = bisect_left(positions, start)
        return positions[index] if index < len(positions) else None


def get_text(blocks: Sequence[Mapping[str, Any]]) -> str:
    """Convert blocks to plain text.

    Args:
        blocks: A sequence of Slack block elements (list or tuple of dicts).

    Returns:
        str: The plain text representation of the blocks.

    """
    text = []

    for block in blocks:
        match block.get("type"):
            case "section":
                if "text" in block and block["text"].get("type") in ("mrkdwn", "plain_text"):
                    section_text = block["text"]["text"]
                    if block["text"].get("type") == "mrkdwn":
                        text.append(strip_markdown(section_text))
                    else:
                        text.append(section_text)
                elif "fields" in block:
                    text.append(
                        NL.join(
                            strip_markdown(field["text"])
                            for field in block["fields"]
                            if field.get("type") == "mrkdwn"
                        )
                    )
            case "divider":
                text.append("---")
            case "context":
                text.append(
                    NL.join(
                        strip_markdown(element["text"])
                        for element in block["elements"]
                        if element.get("type") == "mrkdwn"
                    )
                )
            case "actions":
                text.append(
                    NL.join(
                        strip_markdown(element["text"]["text"])
                        for element in block["elements"]
                        if element.get("type") == "button"
                    )
                )
            # TODO(arkid15r): consider removing this.
            case "image":
                text.append(f"Image: {block.get('image_url', '')}")
            case "header":
                if "text" in block and block["text"].get("type") == "plain_text":
                    text.append(block["text"]["text"])

    return NL.join(text).strip()


def preview_text(text: str, limit: int = PREVIEW_LIMIT) -> str:
    """Return a truncated, sanitized preview for modal and alert embeds."""
    return sanitize_mrkdwn(truncate_chars(text or "", limit))


def quote_mrkdwn(text: str) -> str:
    """Prefix each line so Slack renders a multiline blockquote."""
    if not text:
        return ""
    return "\n".join(f">{line}" for line in text.split("\n"))


def fit_quoted_mrkdwn(text: str, limit: int) -> str:
    """Sanitize and quote text so the formatted result is at most limit characters."""
    if limit <= 0:
        return ""
    raw = text or ""
    low, high = 0, len(raw)
    best = ""
    while low <= high:
        mid = (low + high) // 2
        formatted = quote_mrkdwn(sanitize_mrkdwn(raw[:mid]))
        if len(formatted) <= limit:
            best = formatted
            low = mid + 1
        else:
            high = mid - 1
    return best


def visible_len(text: str) -> int:
    """Count characters the way Django Truncator.chars does (skip combining marks)."""
    return sum(1 for char in text if not unicodedata.combining(char))


def prefix_by_visible_len(text: str, limit: int) -> str:
    """Return a prefix with at most limit non-combining characters."""
    if limit <= 0:
        return ""
    visible = 0
    end = 0
    for index, char in enumerate(text):
        if unicodedata.combining(char):
            end = index + 1
            continue
        if visible >= limit:
            break
        visible += 1
        end = index + 1
    return text[:end]


def truncate_chars(text: str, limit: int, ellipsis: str = "...") -> str:
    """Truncate text to at most limit visible characters, dependency-free.

    Mirrors Django Truncator.chars for NFC normalization and combining marks, and
    caps the ellipsis so the result never exceeds the requested limit.
    """
    if limit <= 0:
        return ""

    text = unicodedata.normalize("NFC", text)
    if visible_len(text) <= limit:
        return text

    ellipsis = prefix_by_visible_len(ellipsis, limit)
    keep = limit - visible_len(ellipsis)
    return f"{prefix_by_visible_len(text, keep)}{ellipsis}"


def sanitize_mrkdwn(text: str) -> str:
    """Escape characters that break Slack mrkdwn in quoted previews."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("*", "\\*")
        .replace("_", "\\_")
        .replace("~", "\\~")
        .replace("`", "\\`")
    )


def strip_markdown(text: str) -> str:
    """Strip markdown formatting.

    Args:
        text (str): The text with markdown formatting.

    Returns:
        str: The text with markdown formatting removed.

    """
    return SLACK_LINK_PATTERN.sub(r"\2 (\1)", text).replace("*", "")
