"""Management command for linking pull requests to issues via closing keywords."""

from __future__ import annotations

import logging
import re
import string
from typing import TYPE_CHECKING

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from apps.common.models import BATCH_SIZE
from apps.github.models.issue import Issue
from apps.github.models.pull_request import PullRequest
from apps.github.models.repository import Repository

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from django.db.models import QuerySet

logger: logging.Logger = logging.getLogger(__name__)

CLOSING_KEYWORD_RE = re.compile(
    r"\b(?:close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved)\b"
    r"(?:\s*:\s*|\s+)"
    r"(?:"
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/issues/(\d+)"
    r"|([A-Za-z0-9][A-Za-z0-9_-]*)/([A-Za-z0-9._-]+)#(\d+)"
    r"|#(\d+)"
    r")\b",
    re.IGNORECASE,
)
HTML_COMMENT_CLOSE = "-->"
HTML_COMMENT_OPEN = "<!--"
INDENT_CODE_THRESHOLD = 4
MAX_HEADING_LEVEL = 6
MAX_ISSUE_NUMBER = (1 << 63) - 1
MAX_ISSUE_NUMBER_DIGITS = len(str(MAX_ISSUE_NUMBER))
MAX_LIST_DIGITS = 9
MIN_FENCE_LEN = 3
REPO_PATH_PARTS_COUNT = 2
SPECIAL_TEXT_RE = re.compile(r"`|<!--|\\")
TAB_STOP = 4


def _measure_indent(text: str, start_col: int = 0) -> tuple[int, str]:
    """Measure leading visual indentation in spaces and return remaining text.

    Args:
        text (str): Input line segment.
        start_col (int, optional): Starting visual column before ``text``.
            Defaults to 0.

    Returns:
        tuple[int, str]: Visual column indentation and remainder after whitespace.

    """
    cols = 0
    idx = 0
    while idx < len(text):
        char = text[idx]
        if char == " ":
            cols += 1
        elif char == "\t":
            cols += TAB_STOP - ((start_col + cols) % TAB_STOP)
        else:
            break
        idx += 1
    return cols, text[idx:]


def _split_quote_prefixes(line: str, max_quotes: int | None = None) -> tuple[int, str]:
    """Strip CommonMark blockquote prefixes and return quote depth and remainder.

    Args:
        line (str): Single line without trailing newline characters.
        max_quotes (int, optional): Maximum quote markers to strip. Defaults to None.

    Returns:
        tuple[int, str]: Number of stripped ``>`` markers and remaining text.

    """
    depth = 0
    current = line
    while max_quotes is None or depth < max_quotes:
        indent, stripped = _measure_indent(current)
        if indent >= INDENT_CODE_THRESHOLD or not stripped.startswith(">"):
            break
        after_marker = stripped[1:]
        if after_marker.startswith((" ", "\t")):
            after_marker = after_marker[1:]
        current = after_marker
        depth += 1
    return depth, current


def _parse_list_marker(text: str) -> tuple[int, str] | None:
    """Parse a CommonMark list marker and return its continuation indent and content.

    Args:
        text (str): Line text with leading quote prefixes already stripped.

    Returns:
        tuple[int, str] | None: ``(continuation_indent, content)`` if a list marker
            begins the line, otherwise ``None``.

    """
    indent, stripped = _measure_indent(text)
    if indent >= INDENT_CODE_THRESHOLD or not stripped:
        return None

    marker_len = 0
    if stripped[0] in {"-", "*", "+"}:
        marker_len = 1
    else:
        while marker_len < len(stripped) and marker_len < MAX_LIST_DIGITS:
            if not stripped[marker_len].isdigit():
                break
            marker_len += 1
        if (
            marker_len == 0
            or marker_len >= len(stripped)
            or stripped[marker_len] not in {".", ")"}
        ):
            return None
        marker_len += 1

    rest = stripped[marker_len:]
    if not rest:
        return indent + marker_len + 1, ""
    if rest[0] not in {" ", "\t"}:
        return None
    space_cols, content = _measure_indent(rest, start_col=indent + marker_len)
    padding = 1 if space_cols > INDENT_CODE_THRESHOLD or not content else space_cols
    item_content = (
        " " * (space_cols - 1) + content if space_cols > INDENT_CODE_THRESHOLD else content
    )
    return indent + marker_len + padding, item_content


def _is_fence_open(text: str) -> tuple[str, int] | None:
    """Return fence marker and length if ``text`` opens a CommonMark fenced block."""
    indent, stripped = _measure_indent(text)
    if indent >= INDENT_CODE_THRESHOLD or not stripped or stripped[0] not in {"`", "~"}:
        return None
    marker = stripped[0]
    count = 0
    while count < len(stripped) and stripped[count] == marker:
        count += 1
    if count < MIN_FENCE_LEN or (marker == "`" and "`" in stripped[count:]):
        return None
    return marker, count


def _is_fence_close(text: str, fence_char: str, fence_len: int) -> bool:
    """Return whether ``text`` closes an active fenced code block."""
    indent, stripped = _measure_indent(text)
    if indent >= INDENT_CODE_THRESHOLD:
        return False
    trimmed = stripped.rstrip(" \t")
    return len(trimmed) >= fence_len and set(trimmed) == {fence_char}


def _is_setext_underline(text: str) -> bool:
    """Return whether ``text`` is a CommonMark Setext heading underline."""
    indent, stripped = _measure_indent(text)
    trimmed = stripped.rstrip(" \t")
    return (
        indent < INDENT_CODE_THRESHOLD
        and bool(trimmed)
        and len(set(trimmed)) == 1
        and trimmed[0] in {"=", "-"}
    )


def _is_thematic_break(text: str) -> bool:
    """Return whether ``text`` is a CommonMark thematic break."""
    indent, stripped = _measure_indent(text)
    if indent >= INDENT_CODE_THRESHOLD:
        return False
    compact = stripped.replace(" ", "").replace("\t", "")
    return (
        len(compact) >= MIN_FENCE_LEN and len(set(compact)) == 1 and compact[0] in {"-", "*", "_"}
    )


def _parse_hash_heading(text: str) -> str | None:
    """Return heading content if ``text`` is a CommonMark hash heading, else ``None``."""
    indent, stripped = _measure_indent(text)
    if indent >= INDENT_CODE_THRESHOLD or not stripped.startswith("#"):
        return None
    hashes = 0
    while hashes < len(stripped) and stripped[hashes] == "#":
        hashes += 1
    if hashes > MAX_HEADING_LEVEL:
        return None
    if hashes == len(stripped) or stripped[hashes] in {" ", "\t"}:
        return stripped[hashes:].strip(" \t")
    return None


def _find_closing_backticks(text: str, start: int, target_len: int) -> int:
    """Find the next backtick run at or after ``start`` matching ``target_len``.

    Args:
        text (str): Input text to search.
        start (int): Inclusive start index.
        target_len (int): Exact backtick run length to match.

    Returns:
        int: Start index of the matching backtick run, or ``-1`` if not found.

    """
    pos = start
    length = len(text)
    while pos < length:
        tick_start = text.find("`", pos)
        if tick_start == -1:
            return -1
        tick_end = tick_start + 1
        while tick_end < length and text[tick_end] == "`":
            tick_end += 1
        if tick_end - tick_start == target_len:
            return tick_start
        pos = tick_end
    return -1


def _strip_inline_code_and_comments(text: str) -> tuple[str, bool]:
    """Strip inline code spans and HTML comments left-to-right within one block.

    Args:
        text (str): Paragraph or heading block text.

    Returns:
        tuple[str, bool]: Sanitized text and whether an unclosed ``<!--`` remains open.

    """
    chunks: list[str] = []
    pos = 0
    length = len(text)

    while pos < length:
        if text[pos] == "`":
            tick_end = pos + 1
            while tick_end < length and text[tick_end] == "`":
                tick_end += 1
            tick_len = tick_end - pos
            close_pos = _find_closing_backticks(text, tick_end, tick_len)
            if close_pos == -1:
                chunks.append(text[pos:tick_end])
                pos = tick_end
            else:
                chunks.append(" ")
                pos = close_pos + tick_len
        elif text.startswith(HTML_COMMENT_OPEN, pos):
            chunks.append(" ")
            close_pos = text.find(HTML_COMMENT_CLOSE, pos + len(HTML_COMMENT_OPEN))
            if close_pos == -1:
                return "".join(chunks), True
            pos = close_pos + len(HTML_COMMENT_CLOSE)
        elif text[pos] == "\\":
            step = 2 if pos + 1 < length and text[pos + 1] in string.punctuation else 1
            chunks.append(text[pos : pos + step])
            pos += step
        else:
            match = SPECIAL_TEXT_RE.search(text, pos)
            next_pos = match.start() if match else length
            chunks.append(text[pos:next_pos])
            pos = next_pos

    return "".join(chunks), False


class _MarkdownSanitizer:
    """CommonMark-aware block and inline sanitizer for pull request bodies."""

    def __init__(self) -> None:
        """Initialize the Markdown sanitizer state."""
        self.blocks: list[str] = []
        self.current_lines: list[str] = []
        self.fence_char: str | None = None
        self.fence_len = 0
        self.fence_quote_depth = 0
        self.fence_min_indent = 0
        self.list_indent = 0
        self.in_comment = False
        self.comment_from_block = False
        self.after_blank = True

    def _flush_paragraph(self) -> None:
        """Sanitize and emit accumulated paragraph lines."""
        if not self.current_lines:
            return
        sanitized, unclosed_comment = _strip_inline_code_and_comments(
            "\n".join(self.current_lines)
        )
        self.current_lines.clear()
        if sanitized:
            self.blocks.append(sanitized)
        if unclosed_comment:
            self.in_comment = True

    def _handle_comment_line(self, line: str) -> str | None:
        """Consume an active multiline HTML comment and return any trailing prose."""
        close_pos = line.find(HTML_COMMENT_CLOSE)
        if close_pos == -1:
            return None
        self.in_comment = False
        return " " + line[close_pos + len(HTML_COMMENT_CLOSE) :]

    def _handle_fence_line(self, line: str) -> bool:
        """Consume a line inside an active fenced code block when context matches."""
        quote_depth, content = _split_quote_prefixes(line, max_quotes=self.fence_quote_depth)
        if quote_depth < self.fence_quote_depth:
            self.fence_char = None
            return False

        indent, stripped = _measure_indent(content)
        if self.fence_min_indent > 0 and stripped and indent < self.fence_min_indent:
            self.fence_char = None
            return False

        rel_content = (
            " " * (indent - self.fence_min_indent) + stripped
            if self.fence_min_indent > 0
            else content
        )
        if _is_fence_close(rel_content, self.fence_char or "", self.fence_len):
            self.fence_char = None
        return True

    def _handle_container_and_blank(self, raw_line: str) -> tuple[str, int] | None:
        """Handle blank lines, list markers, and indented code blocks."""
        quote_depth, content = _split_quote_prefixes(raw_line)
        indent, stripped = _measure_indent(content)

        if not stripped:
            self._flush_paragraph()
            self.after_blank = True
            return None

        if (
            quote_depth == 0
            and self.list_indent > 0
            and self.after_blank
            and indent < self.list_indent
            and _parse_list_marker(content) is None
        ):
            self.list_indent = 0

        if list_parsed := _parse_list_marker(content):
            self._flush_paragraph()
            self.list_indent, item_content = list_parsed
            self.after_blank = False
            if _measure_indent(item_content)[0] >= INDENT_CODE_THRESHOLD:
                return None
            return item_content, quote_depth

        has_list_indent = quote_depth == 0 and self.list_indent > 0
        rel_indent = indent - self.list_indent if has_list_indent else indent
        if rel_indent >= INDENT_CODE_THRESHOLD and (self.after_blank or not self.current_lines):
            self._flush_paragraph()
            self.after_blank = False
            return None

        self.after_blank = False
        return content, quote_depth

    def _consume_leading_comments(self, text: str) -> str | None:
        """Strip leading HTML comments and return any trailing inline prose.

        Args:
            text (str): Line text starting with or following an HTML comment.

        Returns:
            str | None: Remaining inline prose, or ``None`` if only whitespace remains
                or an unclosed comment stays open.

        """
        current = text
        while (stripped := current.lstrip(" \t")).startswith(HTML_COMMENT_OPEN):
            close_pos = stripped.find(HTML_COMMENT_CLOSE, len(HTML_COMMENT_OPEN))
            if close_pos == -1:
                self.in_comment = True
                return None
            current = " " + stripped[close_pos + len(HTML_COMMENT_CLOSE) :]
        return current if current.strip() else None

    def _emit_standalone_prose(self, text: str) -> None:
        """Sanitize trailing prose after a block-level comment as a separate block.

        Args:
            text (str): Trailing inline text on the same line after ``-->``.

        """
        sanitized, unclosed = _strip_inline_code_and_comments(text)
        if sanitized.strip():
            self.blocks.append(sanitized)
        if unclosed:
            self.in_comment = True
            self.comment_from_block = True

    def _consume_comment_trailing(self, trailing: str) -> None:
        """Handle trailing inline prose after a multiline HTML comment closes.

        Args:
            trailing (str): Remainder of the line following ``-->``.

        """
        from_block = self.comment_from_block
        self.comment_from_block = False
        if (remaining := self._consume_leading_comments(trailing)) is not None:
            self.after_blank = False
            if from_block:
                self._emit_standalone_prose(remaining)
            else:
                self.current_lines.append(remaining)
        elif from_block and self.in_comment:
            self.comment_from_block = True

    def _flush_with_comment_check(self, raw_line: str) -> bool:
        """Flush buffered paragraph lines and consume ``raw_line`` if a comment opened."""
        self._flush_paragraph()
        if not self.in_comment:
            return False
        if (trailing := self._handle_comment_line(raw_line)) is not None:
            self._consume_comment_trailing(trailing)
        return True

    def _process_prose_line(self, raw_line: str, content: str, quote_depth: int) -> None:
        """Process a non-comment, non-fence line for block boundaries or prose."""
        if fence := _is_fence_open(content):
            if not self._flush_with_comment_check(raw_line):
                self.fence_char, self.fence_len = fence
                self.fence_quote_depth = quote_depth
                self.fence_min_indent = self.list_indent if quote_depth == 0 else 0
            return

        if (self.current_lines and _is_setext_underline(content)) or _is_thematic_break(content):
            self._flush_with_comment_check(raw_line)
            return

        if (heading := _parse_hash_heading(content)) is not None:
            if not self._flush_with_comment_check(raw_line):
                sanitized, unclosed = _strip_inline_code_and_comments(heading)
                if sanitized.strip():
                    self.blocks.append(sanitized)
                self.in_comment = unclosed
            return

        if content.lstrip(" \t").startswith(HTML_COMMENT_OPEN):
            if not self._flush_with_comment_check(raw_line):
                if (trailing := self._consume_leading_comments(content)) is not None:
                    self._emit_standalone_prose(trailing)
                if self.in_comment:
                    self.comment_from_block = True
            return

        self.current_lines.append(content)

    def feed_line(self, raw_line: str) -> None:
        """Process a single line of Markdown input."""
        raw_line = raw_line.expandtabs(TAB_STOP)
        if self.in_comment:
            trailing = self._handle_comment_line(raw_line)
            if trailing is None:
                return
            self._consume_comment_trailing(trailing)
            return

        if self.fence_char is not None and self._handle_fence_line(raw_line):
            return

        prepared = self._handle_container_and_blank(raw_line)
        if prepared is None:
            return
        content, quote_depth = prepared
        self._process_prose_line(raw_line, content, quote_depth)

    def finish(self) -> list[str]:
        """Flush any remaining buffered lines and return sanitized blocks."""
        self._flush_paragraph()
        return self.blocks


def extract_issue_references(body: str) -> list[tuple[str | None, str | None, int]]:
    """Extract closing-keyword issue references from a pull request body.

    Ignore references inside fenced code blocks, indented code blocks, inline
    code spans, and HTML comments.

    Args:
        body (str): Raw pull request body text.

    Returns:
        list[tuple[str | None, str | None, int]]: Unique issue references as
            ``(owner, repository, number)`` tuples, where ``owner`` and
            ``repository`` are ``None`` for same-repository ``#number`` references.

    """
    if not body:
        return []

    sanitizer = _MarkdownSanitizer()
    for line in body.splitlines():
        sanitizer.feed_line(line)

    references: dict[tuple[str | None, str | None, int], None] = {}
    for block in sanitizer.finish():
        for match in CLOSING_KEYWORD_RE.finditer(block):
            url_owner, url_repo, url_num, cross_owner, cross_repo, cross_num, local_num = (
                match.groups()
            )
            if url_num is not None:
                num_str = url_num
                owner: str | None = url_owner.lower()
                repo: str | None = url_repo.lower()
            elif cross_num is not None:
                num_str = cross_num
                owner = cross_owner.lower()
                repo = cross_repo.lower()
            else:
                num_str = local_num
                owner = None
                repo = None

            if len(num_str) > MAX_ISSUE_NUMBER_DIGITS:
                continue
            issue_number = int(num_str)
            if 1 <= issue_number <= MAX_ISSUE_NUMBER:
                references[(owner, repo, issue_number)] = None

    return list(references)


def _register_repository(
    repo_id_by_key: dict[tuple[str, str], int],
    repository: Repository,
) -> None:
    """Index a repository by its lowercase owner/organization login and key.

    Args:
        repo_id_by_key (dict[tuple[str, str], int]): Mapping of
            ``(owner_login, repo_key)`` to repository ID.
        repository (Repository): Repository instance to register.

    """
    repo_key = (repository.key or repository.name).lower()
    if repository.owner and repository.owner.login:
        repo_id_by_key[(repository.owner.login.lower(), repo_key)] = repository.id
    if repository.organization and repository.organization.login:
        repo_id_by_key[(repository.organization.login.lower(), repo_key)] = repository.id


class Command(BaseCommand):
    help = "Link pull requests to issues via closing keywords in PR body (e.g., 'closes #123')."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Add command-line arguments to the parser.

        Args:
            parser (ArgumentParser): The argument parser instance.

        """
        parser.add_argument(
            "--repository",
            required=False,
            type=str,
            help="Filter pull requests by repository (e.g. 'OWASP/Nest' or 'Nest').",
        )
        parser.add_argument(
            "--batch-size",
            default=BATCH_SIZE,
            required=False,
            type=int,
            help=f"Number of pull requests to process per batch (default: {BATCH_SIZE}).",
        )
        parser.add_argument(
            "--offset",
            default=0,
            required=False,
            type=int,
            help="Starting pull request offset (default: 0).",
        )

    def _get_queryset(self, repository: str | None = None) -> QuerySet[PullRequest]:
        """Build the pull request queryset with optional repository scoping.

        Args:
            repository (str, optional): Repository filter as ``owner/name`` or key.
                Defaults to None.

        Returns:
            QuerySet[PullRequest]: Ordered pull request queryset.

        Raises:
            CommandError: If the repository filter format is invalid.

        """
        queryset = (
            PullRequest.objects.select_related(
                "repository",
                "repository__owner",
                "repository__organization",
            )
            .prefetch_related("related_issues")
            .order_by("id")
        )

        if repository is None:
            return queryset

        normalized_repo = repository.strip()
        if not normalized_repo:
            message = "Repository filter cannot be empty."
            raise CommandError(message)

        if "/" in normalized_repo:
            parts = [part.strip() for part in normalized_repo.split("/")]
            if len(parts) != REPO_PATH_PARTS_COUNT or not all(parts):
                message = (
                    f"Invalid repository format '{repository}'. Expected 'owner/name' or 'name'."
                )
                raise CommandError(message)
            owner, repo_name = parts
            return queryset.filter(
                Q(repository__owner__login__iexact=owner)
                | Q(repository__organization__login__iexact=owner),
                repository__key=repo_name.lower(),
            )

        return queryset.filter(repository__key=normalized_repo.lower())

    def _resolve_batch_issues(
        self,
        batch_prs: list[PullRequest],
    ) -> list[dict[int, int]]:
        """Resolve referenced issue IDs and numbers for a batch of pull requests.

        Args:
            batch_prs (list[PullRequest]): Pull request instances in the current batch.

        Returns:
            list[dict[int, int]]: Per-PR mappings of resolved ``issue_id`` to
                ``issue_number`` aligned by index with ``batch_prs``.

        """
        repo_id_by_key: dict[tuple[str, str], int] = {}
        missing_cross_repos: set[tuple[str, str]] = set()
        refs_per_pr: list[list[tuple[str | None, str | None, int]]] = []

        for pr in batch_prs:
            if not pr.repository:
                logger.info("Skipping PR #%s: no repository", pr.number)
                refs_per_pr.append([])
                continue

            _register_repository(repo_id_by_key, pr.repository)
            refs = extract_issue_references(pr.body or "")
            refs_per_pr.append(refs)
            for owner, repo_name, _ in refs:
                if (
                    owner is not None
                    and repo_name is not None
                    and (owner, repo_name) not in repo_id_by_key
                ):
                    missing_cross_repos.add((owner, repo_name))

        if missing_cross_repos:
            missing_keys = {repo_name for _, repo_name in missing_cross_repos}
            for repo in Repository.objects.select_related("owner", "organization").filter(
                Q(owner__isnull=False) | Q(organization__isnull=False),
                key__in=missing_keys,
            ):
                _register_repository(repo_id_by_key, repo)

        issue_pairs_per_pr: list[list[tuple[int, int]]] = []
        all_repo_ids: set[int] = set()
        all_numbers: set[int] = set()

        for pr, refs in zip(batch_prs, refs_per_pr, strict=True):
            pairs: list[tuple[int, int]] = []
            if pr.repository:
                for owner, repo_name, number in refs:
                    target_repo_id = (
                        pr.repository.id
                        if owner is None or repo_name is None
                        else repo_id_by_key.get((owner, repo_name))
                    )
                    if target_repo_id is not None:
                        pairs.append((target_repo_id, number))
                        all_repo_ids.add(target_repo_id)
                        all_numbers.add(number)
            issue_pairs_per_pr.append(pairs)

        issues_by_key: dict[tuple[int, int], int] = {}
        if all_repo_ids and all_numbers:
            issues_by_key = {
                (repo_id, number): issue_id
                for issue_id, repo_id, number in Issue.objects.filter(
                    repository_id__in=all_repo_ids,
                    number__in=all_numbers,
                ).values_list("id", "repository_id", "number")
            }

        resolved_per_pr: list[dict[int, int]] = []
        for pairs in issue_pairs_per_pr:
            resolved: dict[int, int] = {}
            for target_repo_id, number in pairs:
                if (issue_id := issues_by_key.get((target_repo_id, number))) is not None:
                    resolved[issue_id] = number
            resolved_per_pr.append(resolved)

        return resolved_per_pr

    def _reconcile_pr_links(
        self,
        pr: PullRequest,
        desired_numbers_by_id: dict[int, int],
    ) -> tuple[int, int]:
        """Reconcile a pull request's ``related_issues`` M2M links under row lock.

        Args:
            pr (PullRequest): Pull request instance with prefetched ``related_issues``.
            desired_numbers_by_id (dict[int, int]): Desired ``issue_id`` to
                ``issue_number`` mapping resolved from ``pr.body``.

        Returns:
            tuple[int, int]: Counts of ``(linked, unlinked)`` issues applied.

        """
        existing_ids = {issue.id for issue in pr.related_issues.all()}
        desired_ids = set(desired_numbers_by_id)

        if existing_ids == desired_ids:
            return 0, 0

        with transaction.atomic():
            locked_body = (
                PullRequest.objects.select_for_update()
                .filter(pk=pr.id)
                .values_list("body", flat=True)
                .first()
            )
            if locked_body is None or (locked_body or "") != (pr.body or ""):
                logger.info(
                    "Skipping PR #%s: body changed or PR deleted concurrently",
                    pr.number,
                )
                return 0, 0

            current_numbers_by_id = dict(pr.related_issues.values_list("id", "number"))
            current_ids = set(current_numbers_by_id)
            to_add = desired_ids - current_ids
            to_remove = current_ids - desired_ids

            if to_remove:
                pr.related_issues.remove(*to_remove)
            if to_add:
                pr.related_issues.add(*to_add)

        if to_add:
            added_refs = ", ".join(
                f"#{number}" for number in sorted(desired_numbers_by_id[i] for i in to_add)
            )
            self.stdout.write(
                f"Linked PR #{pr.number} ({pr.repository.name}) -> Issues {added_refs}"
            )

        if to_remove:
            removed_refs = ", ".join(
                f"#{number}" for number in sorted(current_numbers_by_id[i] for i in to_remove)
            )
            self.stdout.write(
                f"Unlinked PR #{pr.number} ({pr.repository.name}) -> Issues {removed_refs}"
            )

        return len(to_add), len(to_remove)

    def handle(self, *args, **options) -> None:
        """Execute the command to synchronize pull request issue links.

        Args:
            *args: Variable length argument list.
            **options: Parsed command-line options.

        Raises:
            CommandError: If ``--batch-size``, ``--offset``, or ``--repository`` is invalid.

        """
        batch_size = BATCH_SIZE if options.get("batch_size") is None else options["batch_size"]
        offset = 0 if options.get("offset") is None else options["offset"]
        repository = options.get("repository")

        if batch_size < 1:
            message = "Batch size must be a positive integer."
            raise CommandError(message)
        if offset < 0:
            message = "Offset must be a non-negative integer."
            raise CommandError(message)

        logger.info("Synchronizing PR links to issues using closing keywords")

        queryset = self._get_queryset(repository)
        linked_count = 0
        unlinked_count = 0
        last_id: int | None = None

        while True:
            batch_qs = (
                queryset[offset : offset + batch_size]
                if last_id is None
                else queryset.filter(id__gt=last_id)[:batch_size]
            )
            batch_prs = list(batch_qs)
            if not batch_prs:
                break

            resolved_per_pr = self._resolve_batch_issues(batch_prs)
            for pr, desired_numbers_by_id in zip(batch_prs, resolved_per_pr, strict=True):
                if not pr.repository:
                    continue
                added, removed = self._reconcile_pr_links(pr, desired_numbers_by_id)
                linked_count += added
                unlinked_count += removed

            if len(batch_prs) < batch_size:
                break
            last_id = batch_prs[-1].id

        self.stdout.write(f"Linked: {linked_count}, Unlinked: {unlinked_count}")
