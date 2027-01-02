"""Dependency-free Slack text formatting helpers."""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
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


def escape(content: str) -> str:
    """Escape HTML content.

    Args:
        content (str): The HTML content to escape.

    Returns:
        str: The escaped HTML content.

    """
    return escape_html(content, quote=False)


def format_links_for_slack(text: str) -> str:
    """Convert Markdown links to Slack markdown link format.

    Args:
        text (str): The input text that may include Markdown links.

    Returns:
        str: Text with Markdown links converted to Slack markdown links.

    """
    if not text:
        return text

    markdown_link_pattern = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
    return markdown_link_pattern.sub(r"<\2|\1>", text)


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


_INLINE_CODE_PATTERN = re.compile(r"`([^`]*)`")
_BARE_URL_PATTERN = re.compile(r"https?://\S+")
# Trailing characters that are almost always surrounding prose rather than
# part of the URL itself (sentence punctuation), so they're excluded from the
# protected span and left for later passes. Formatting markers are handled
# separately in `_protect_bare_url`, since a lone trailing marker (no partner
# elsewhere in the matched token) behaves like punctuation, but a matched
# pair glued onto the URL (e.g. "https://example.com*bold*") is prose
# formatting that got swept up by the greedy `\S+` match, not URL content.
_URL_TRAILING_PUNCTUATION = frozenset(".,!?:;)>")
_FORMAT_MARKERS = frozenset("*_~")
_BOUNDARY_WHITESPACE = frozenset(" \t\n\r\f\v")


def _is_boundary(char: str) -> bool:
    """Whether a character next to a marker can act as a valid span edge.

    Rather than keeping an allowlist of specific punctuation characters
    (which breaks for every punctuation mark not already on the list, e.g.
    "*a*-*b*" or "*a*|*b*" glued with no separating space), any character
    that isn't alphanumeric counts as a boundary: whitespace, all
    punctuation (including the "\\x00"/"\\x01" placeholder sentinels, which
    are control bytes and so already non-alphanumeric), symbols, and emoji.
    This only widens what counts as a boundary relative to a fixed
    allowlist, so it can't make a previously-rejected position valid.

    Format marker characters themselves are excluded here even though
    they're non-alphanumeric: a *different* marker counts as a boundary
    (handled by a separate check alongside this one, e.g. "*bold*_italic_"),
    but the *same* marker must not, or the scanner would prefer the wrong,
    nearer same-character closer and break nested spans like "**double**".

    A Unicode combining mark (e.g. the standalone accent in a
    decomposed "e\u0301" rendering as "é") is also excluded: it's
    non-alphanumeric on its own, but it's visually and semantically
    still attached to the base letter before it, not a separator, so a
    marker glued onto a decomposed accented word (e.g. the NFD form of
    "café*bold*") should be rejected the same way "snake_case" is.
    """
    return (
        char not in _FORMAT_MARKERS
        and not char.isalnum()
        and not unicodedata.category(char).startswith("M")
    )


# A long run of the same marker character nested around itself (e.g.
# thousands of "*" in a row) peels one layer per scan, which costs
# quadratic time even with the no_closer memoization below, since each
# layer does find a valid closer. Real formatting is never nested this
# deep, so beyond this depth any further matches are left as literal text
# instead of recursed into, bounding the worst case to linear time.
_MAX_NESTING_DEPTH = 50


@dataclass
class _ScanFrame:
    """One level of a formatting span under evaluation, scanned iteratively.

    Spans are tracked as (start, end) offsets into the single shared source
    string rather than copied substrings, so deeply nested same-character
    markers (e.g. thousands of "*" around one character) cost linear, not
    quadratic, memory and time.
    """

    start: int
    end: int
    pos: int
    out: list[str] = field(default_factory=list)
    no_closer: set[str] = field(default_factory=set)


def _strip_format_markers(text: str) -> str:
    """Strip Slack bold/italic/strikethrough markers from already-protected text.

    Markers are matched left to right and their content is stripped,
    so nesting works regardless of which marker is outermost (e.g.
    "_*bold*_" and "**bold**" both reduce to "bold"). A span is only
    treated as a delimiter pair when it sits at a boundary (start/end of
    text, whitespace, or a small set of punctuation/quote characters), and
    content may span multiple lines.

    Nested spans are processed with an explicit stack rather than function
    recursion, so adversarially deep nesting in user-provided Slack text
    cannot raise a RecursionError.
    """
    stack = [_ScanFrame(0, len(text), 0)]
    while True:
        frame = stack[-1]
        i, end, out, no_closer = frame.pos, frame.end, frame.out, frame.no_closer
        if i >= end:
            finished = "".join(out)
            stack.pop()
            if not stack:
                return finished
            stack[-1].out.append(finished)
            continue

        char = text[i]
        if (
            char in _FORMAT_MARKERS
            and char not in no_closer
            and len(stack) <= _MAX_NESTING_DEPTH
            # `no_closer` memoizes marker characters that already failed to
            # find a valid closer in this frame's span, so a long run of
            # unmatched openers (e.g. repeated "*a ") doesn't trigger a
            # forward scan to the end of the span for every single one.
            and (
                i == frame.start
                or _is_boundary(text[i - 1])
                # A *different* marker character immediately before also
                # counts as a boundary, so glued-together spans of distinct
                # markers (e.g. "*bold*_italic_") both strip. The *same*
                # marker character is deliberately excluded here: that case
                # is handled by recursing into the outer pair's content
                # instead (see "**double**" below), and treating it as a
                # boundary too would make the scanner prefer the wrong
                # (nearer, same-character) closer and break that nesting.
                or (text[i - 1] in _FORMAT_MARKERS and text[i - 1] != char)
            )
            and i + 1 < end
            and text[i + 1] not in _BOUNDARY_WHITESPACE
        ):
            j = text.find(char, i + 1, end)
            closed_at = None
            while j != -1:
                if text[j - 1] not in _BOUNDARY_WHITESPACE and (
                    j + 1 == end
                    or _is_boundary(text[j + 1])
                    or (text[j + 1] in _FORMAT_MARKERS and text[j + 1] != char)
                ):
                    closed_at = j
                    break
                j = text.find(char, j + 1, end)
            if closed_at is None:
                no_closer.add(char)
            else:
                frame.pos = closed_at + 1
                stack.append(_ScanFrame(i + 1, closed_at, i + 1))
                continue

        out.append(char)
        frame.pos = i + 1


def strip_markdown(text: str) -> str:
    """Strip markdown formatting.

    Args:
        text (str): The text with markdown formatting.

    Returns:
        str: The text with markdown formatting removed.

    """
    # Protect inline code contents and URL destinations behind placeholders
    # built around a per-call random token, so that even if the input text
    # already contains literal "\x00"/"\x01"-style bytes, restoring them
    # below can't collide with and rewrite that unrelated content.
    nonce = uuid.uuid4().hex

    # Protect inline code contents: drop the backtick delimiters but keep
    # everything between them untouched by the formatting pass below, so a
    # literal command like "/gsoc a _b_ c" survives unchanged.
    code_spans: list[str] = []

    def _protect_code(match: re.Match) -> str:
        code_spans.append(match.group(1))
        return f"\x00{nonce}{len(code_spans) - 1}\x00"

    text = _INLINE_CODE_PATTERN.sub(_protect_code, text)

    # Expand Slack links and protect their URL destinations, so formatting
    # markers inside a URL (snake_case segments, "/_docs_/", parentheses in
    # query strings, etc.) are left untouched, while labels are still
    # processed below.
    url_spans: list[str] = []

    def _expand_link(match: re.Match) -> str:
        url, label = match.group(1), match.group(2)
        url_spans.append(url)
        return f"{label} (\x01{nonce}{len(url_spans) - 1}\x01)"

    text = SLACK_LINK_PATTERN.sub(_expand_link, text)

    # Protect any remaining bare URLs (not part of a labeled Slack link),
    # keeping sentence-final punctuation outside the protected span so a
    # trailing period doesn't get swallowed into the URL. A trailing
    # formatting marker is handled specially: if it closes a matching marker
    # found earlier in the same matched token (e.g. the greedy "\S+" match
    # swept up "*bold*" glued onto a URL with no separating space), the
    # whole pair is excluded from the protected span so it can still be
    # stripped as formatting; a lone trailing marker with no such partner is
    # just treated like trailing punctuation. The end index is only moved
    # backward during the scan, with the url/trailing split performed once
    # via a single slice each, instead of copying a shrinking string on
    # every iteration.
    #
    # Known trade-off: a URL whose path genuinely ends in a complete
    # marker-delimited segment (e.g. ".../a_b_") is indistinguishable, from
    # this token alone, from prose glued onto a URL with no separating space
    # (e.g. ".../path*bold*") -- both are just "<url-ish prefix><marker>
    # content<marker>" with nothing after. There's no reliable syntactic
    # signal here to tell those apart, so this intentionally favors fixing
    # the far more common glued-prose case.
    def _protect_bare_url(match: re.Match) -> str:
        url = match.group(0)
        end = len(url)
        while end > 0:
            char = url[end - 1]
            if char in _URL_TRAILING_PUNCTUATION:
                end -= 1
                continue
            if char in _FORMAT_MARKERS:
                open_at = url.rfind(char, 0, end - 1)
                end = open_at if open_at != -1 else end - 1
                continue
            break
        trailing = url[end:]
        url = url[:end]
        url_spans.append(url)
        return f"\x01{nonce}{len(url_spans) - 1}\x01{trailing}"

    text = _BARE_URL_PATTERN.sub(_protect_bare_url, text)

    text = _strip_format_markers(text)

    # Restore URLs before code: a bare URL immediately followed by an inline
    # code span (protected first) can end up with the code placeholder
    # captured inside the stored URL text. Restoring URLs first reveals any
    # such nested code placeholder so the code pass that follows resolves it.
    # Each category is restored in a single regex pass rather than one
    # `str.replace()` call per token, since the latter rescans the whole
    # string once per placeholder and becomes quadratic for many tokens.
    if url_spans:
        url_placeholder = re.compile(re.escape(f"\x01{nonce}") + r"(\d+)\x01")
        text = url_placeholder.sub(lambda m: url_spans[int(m.group(1))], text)
    if code_spans:
        code_placeholder = re.compile(re.escape(f"\x00{nonce}") + r"(\d+)\x00")
        text = code_placeholder.sub(lambda m: code_spans[int(m.group(1))], text)

    return text
