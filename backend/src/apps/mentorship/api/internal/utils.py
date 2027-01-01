"""Helpers for mentorship GraphQL issue identifiers and name validation."""

from django.db.models import Q
from graphql import GraphQLError
from strawberry.relay import GlobalID

from apps.common.utils import slugify


def get_issue_pk(issue_id: GlobalID) -> int:
    """Validate a Nest issue Relay ID and return its database primary key."""
    if issue_id.type_name != "IssueNode" or not issue_id.node_id.isdecimal():
        msg = "Invalid issue ID."
        raise GraphQLError(msg)
    try:
        issue_pk = int(issue_id.node_id)
    except ValueError as exc:
        msg = "Invalid issue ID."
        raise GraphQLError(msg) from exc
    if issue_pk > 2**63 - 1:
        msg = "Invalid issue ID."
        raise GraphQLError(msg)
    return issue_pk


def validate_unique_mentorship_name(
    model_class,
    name: str,
    *,
    entity_label: str,
    duplicate_message: str,
    similar_message: str,
    filters: dict | None = None,
    exclude_pk: int | None = None,
) -> None:
    """Validate that a mentorship entity name is usable and unique."""
    max_name_length = model_class._meta.get_field("name").max_length  # noqa: SLF001
    max_key_length = model_class._meta.get_field("key").max_length  # noqa: SLF001

    if len(name) > max_name_length:
        msg = f"{entity_label} name is too long. Please use a shorter name."
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})

    key = slugify(name)
    if not key:
        msg = f"{entity_label} name must include at least one A-Z letter or 0-9 digit."
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})
    if len(key) > max_key_length:
        msg = f"{entity_label} name is too long. Please use a shorter name."
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})

    queryset = model_class.objects.filter(Q(name=name) | Q(key=key), **(filters or {}))
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)

    conflicting_name = queryset.values_list("name", flat=True).first()
    if conflicting_name is not None:
        msg = duplicate_message if conflicting_name == name else similar_message
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})
