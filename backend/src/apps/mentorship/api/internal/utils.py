"""Helpers for mentorship GraphQL issue identifiers."""

from strawberry.relay import GlobalID

from apps.mentorship.api.internal.graphql_errors import MentorshipValidationError


def get_issue_pk(issue_id: GlobalID) -> int:
    """Validate a Nest issue Relay ID and return its database primary key."""
    if issue_id.type_name != "IssueNode" or not issue_id.node_id.isdecimal():
        msg = "Invalid issue ID."
        raise MentorshipValidationError(msg, field="issueId")
    try:
        issue_pk = int(issue_id.node_id)
    except ValueError as exc:
        msg = "Invalid issue ID."
        raise MentorshipValidationError(msg, field="issueId") from exc
    if issue_pk > 2**63 - 1:
        msg = "Invalid issue ID."
        raise MentorshipValidationError(msg, field="issueId")
    return issue_pk
