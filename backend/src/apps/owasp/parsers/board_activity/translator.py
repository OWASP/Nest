"""Translator of pydantic to Django board-activity rows."""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from django.contrib.contenttypes.models import ContentType
from django.db import transaction

from apps.common.utils import validate_url
from apps.owasp.models.board_discussion import BoardDiscussion
from apps.owasp.models.board_meeting import BoardMeeting
from apps.owasp.models.board_meeting_action import BoardMeetingAction
from apps.owasp.models.board_motion import BoardMotion
from apps.owasp.models.board_of_directors import BoardOfDirectors
from apps.owasp.models.board_outcome import BoardOutcome
from apps.owasp.models.board_vote import BoardVote
from apps.owasp.models.entity_member import EntityMember
from apps.owasp.parsers.board_activity.schemas import (
    ActionKind,
    ParsedAction,
    ParsedDiscussion,
    ParsedMeeting,
    ParsedMotion,
    ParsedOutcome,
    ParsedPersonRef,
    ParsedVote,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    PersonResolver = Callable[..., list[EntityMember]]

logger = logging.getLogger(__name__)
HOSTNAME_RE = re.compile(r"^(?:[a-zA-Z0-9.-]+|[0-9a-fA-F:]+)$")


def _sanitize_text(value: str, *, max_length: int, field_name: str) -> str:
    """Strip NUL bytes/whitespace and bound text by code points to fit a model limit.

    Args:
        value (str): Raw text extracted for the field.
        max_length (int): Maximum allowed code-point length.
        field_name (str): Target model field name for logging.

    Returns:
        str: Sanitized text truncated to at most ``max_length`` code points.

    """
    cleaned = value.replace("\x00", "").strip()
    if len(cleaned) <= max_length:
        return cleaned

    logger.warning(
        "Truncating BoardMeeting.%s from %d to %d characters.",
        field_name,
        len(cleaned),
        max_length,
    )
    ellipsis = "..."
    if max_length <= len(ellipsis):
        return cleaned[:max_length]
    return f"{cleaned[: max_length - len(ellipsis)]}{ellipsis}"


def _sanitize_url(value: str, *, max_length: int, field_name: str) -> str:
    """Strip whitespace, validate, and bound a URL value for a model URLField.

    Args:
        value (str): Raw URL string extracted for the field.
        max_length (int): Maximum allowed URL character length.
        field_name (str): Target model field name for logging.

    Returns:
        str: Validated URL string, or empty string if invalid or overlong.

    """
    cleaned = value.strip()
    if not cleaned:
        return ""

    hostname = urlparse(cleaned).hostname if validate_url(cleaned) else None
    if not hostname or any(ch.isspace() for ch in cleaned) or not HOSTNAME_RE.match(hostname):
        logger.warning("Dropping invalid URL for BoardMeeting.%s: %r", field_name, value)
        return ""

    if len(cleaned) > max_length:
        logger.warning(
            "Dropping overlong URL for BoardMeeting.%s (%d > %d characters).",
            field_name,
            len(cleaned),
            max_length,
        )
        return ""

    return cleaned


def upsert(parsed: ParsedMeeting, *, source_path: str, source_checksum: str) -> BoardMeeting:
    """Upsert a parsed meeting and its child rows.

    Args:
        parsed (ParsedMeeting): The parsed meeting payload.
        source_path (str): Repo-relative path of the source markdown file.
        source_checksum (str): Git blob SHA of the source file.

    Returns:
        BoardMeeting: The created or updated meeting row.

    """
    with transaction.atomic():
        board, _ = BoardOfDirectors.objects.get_or_create(year=parsed.date.year)

        meeting, _ = BoardMeeting.objects.update_or_create(
            source_path=source_path,
            defaults={
                "attachments": [a.model_dump() for a in parsed.attachments],
                "board": board,
                "call_in_url": _sanitize_url(
                    parsed.call_in_url,
                    max_length=BoardMeeting.MAX_URL_LENGTH,
                    field_name="call_in_url",
                ),
                "date": parsed.date,
                "guests": list(parsed.guests),
                "location": _sanitize_text(
                    parsed.location,
                    max_length=BoardMeeting.MAX_LOCATION_LENGTH,
                    field_name="location",
                ),
                "quorum_present": parsed.quorum_present,
                "recording_url": _sanitize_url(
                    parsed.recording_url,
                    max_length=BoardMeeting.MAX_URL_LENGTH,
                    field_name="recording_url",
                ),
                "source_checksum": source_checksum,
                "title": _sanitize_text(
                    parsed.title,
                    max_length=BoardMeeting.MAX_TITLE_LENGTH,
                    field_name="title",
                ),
                "type": parsed.type,
            },
        )

        delete_meeting_children(meeting)

        board_content_type = ContentType.objects.get_for_model(BoardOfDirectors)
        resolve = build_person_resolver(board, board_content_type)

        meeting.attendees.set(resolve(parsed.attendees, EntityMember.Role.MEMBER))
        meeting.absentees.set(resolve(parsed.absentees, EntityMember.Role.MEMBER))

        for order, action in enumerate(parsed.actions, start=1):
            create_action(meeting, order, action, resolve)

    return meeting


def delete_meeting_children(meeting: BoardMeeting) -> None:
    """Delete all action rows and their referenced children for a meeting.

    Args:
        meeting (BoardMeeting): The meeting whose agenda should be cleared.

    """
    meeting.clear_agenda()


def build_person_resolver(
    board: BoardOfDirectors, board_content_type: ContentType
) -> PersonResolver:
    """Build a person to EntityMember resolver bound to a board year.

    Args:
        board (BoardOfDirectors): The board year to bind the resolver to.
        board_content_type (ContentType): ContentType for BoardOfDirectors.

    Returns:
        PersonResolver: A resolver callable.

    """

    def resolver(people: Iterable[ParsedPersonRef], role) -> list[EntityMember]:
        return [resolve_person(board, board_content_type, person.name, role) for person in people]

    return resolver


def resolve_person(
    board: BoardOfDirectors,
    board_content_type: ContentType,
    name: str,
    role,
) -> EntityMember:
    """Get or create an EntityMember for a named person on a board.

    Args:
        board (BoardOfDirectors): The board year to attach the person to.
        board_content_type (ContentType): ContentType for BoardOfDirectors.
        name (str): The person's source-text name.
        role: An EntityMember.Role value assigned when a new row is created.

    Returns:
        EntityMember: The resolved entity member row.

    """
    member, _ = EntityMember.objects.get_or_create(
        entity_id=board.id,
        entity_type=board_content_type,
        member_name=name,
        role=role,
    )
    return member


def create_discussion(discussion: ParsedDiscussion, resolve: PersonResolver) -> BoardDiscussion:
    """Create a BoardDiscussion row from parsed input.

    Args:
        discussion (ParsedDiscussion): The parsed discussion payload.
        resolve (PersonResolver): Person resolver from build_person_resolver.

    Returns:
        BoardDiscussion: The created row.

    """
    row = BoardDiscussion.objects.create(
        description=discussion.description,
        topic=discussion.topic,
    )
    row.participants.set(resolve(discussion.participants, EntityMember.Role.MEMBER))
    return row


def create_motion(motion: ParsedMotion, resolve: PersonResolver) -> BoardMotion:
    """Create a BoardMotion row and any attached vote from parsed input.

    Args:
        motion (ParsedMotion): The parsed motion payload.
        resolve (PersonResolver): Person resolver from build_person_resolver.

    Returns:
        BoardMotion: The created row.

    """
    sponsor = resolve([motion.sponsor], EntityMember.Role.MEMBER)[0] if motion.sponsor else None
    second = resolve([motion.second], EntityMember.Role.MEMBER)[0] if motion.second else None

    row = BoardMotion.objects.create(
        background=motion.background,
        description=motion.description,
        references=[r.model_dump() for r in motion.references],
        second=second,
        sponsor=sponsor,
        title=motion.title,
    )

    if motion.vote:
        create_vote(row, motion.vote, resolve)

    return row


def create_outcome(outcome: ParsedOutcome, resolve: PersonResolver) -> BoardOutcome:
    """Create a BoardOutcome row from parsed input.

    Args:
        outcome (ParsedOutcome): The parsed outcome payload.
        resolve (PersonResolver): Person resolver from build_person_resolver.

    Returns:
        BoardOutcome: The created row.

    """
    try:
        due_date = date.fromisoformat(outcome.due_date) if outcome.due_date else None
    except ValueError:
        due_date = None

    row = BoardOutcome.objects.create(
        description=outcome.description,
        due_date=due_date,
        status=outcome.status,
    )
    row.assignees.set(resolve(outcome.assignees, EntityMember.Role.MEMBER))
    return row


def create_vote(motion: BoardMotion, vote: ParsedVote, resolve: PersonResolver) -> BoardVote:
    """Create a BoardVote row attached to the given motion.

    Args:
        motion (BoardMotion): The motion the vote applies to.
        vote (ParsedVote): The parsed vote payload.
        resolve (PersonResolver): Person resolver from build_person_resolver.

    Returns:
        BoardVote: The created row.

    """
    row = BoardVote.objects.create(
        motion=motion,
        result=vote.result,
        tally=vote.tally,
        type=vote.type,
    )
    row.in_favor.set(resolve(vote.in_favor, EntityMember.Role.MEMBER))
    row.against.set(resolve(vote.against, EntityMember.Role.MEMBER))
    row.abstain.set(resolve(vote.abstain, EntityMember.Role.MEMBER))
    row.recused.set(resolve(vote.recused, EntityMember.Role.MEMBER))
    return row


ACTION_CREATORS = {
    ActionKind.DISCUSSION: create_discussion,
    ActionKind.MOTION: create_motion,
    ActionKind.OUTCOME: create_outcome,
}


def create_action(
    meeting: BoardMeeting,
    order: int,
    action: ParsedAction,
    resolve: PersonResolver,
) -> None:
    """Create the child row for a parsed action and link it to the meeting.

    Args:
        meeting (BoardMeeting): The parent meeting.
        order (int): position in the agenda.
        action (ParsedAction): The parsed action payload.
        resolve (PersonResolver): Person resolver from build_person_resolver.

    Raises:
        ValueError: If the action's kind has no matching payload.

    """
    payload = getattr(action, action.kind)
    if not payload:
        message = f"ParsedAction(kind={action.kind}) has no matching payload."
        raise ValueError(message)

    row = ACTION_CREATORS[action.kind](payload, resolve)
    BoardMeetingAction.objects.create(
        meeting=meeting,
        order=order,
        **{action.kind: row},
    )
