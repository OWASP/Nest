"""Tests for mentorship internal API utilities."""

from unittest.mock import MagicMock

import pytest
from django.db.models import Q
from graphql import GraphQLError
from strawberry.relay import GlobalID

from apps.mentorship.api.internal.utils import get_issue_pk, validate_unique_mentorship_name


@pytest.mark.parametrize("node_id", ["101", str(2**31), str(2**63 - 1)])
def test_get_issue_pk(node_id):
    """Use the node's database ID rather than a GitHub issue number."""
    assert get_issue_pk(GlobalID("IssueNode", node_id)) == int(node_id)


@pytest.mark.parametrize(
    "issue_id",
    [
        GlobalID("UserNode", "101"),
        GlobalID("IssueNode", "invalid"),
        GlobalID("IssueNode", "-1"),
        GlobalID("IssueNode", ""),
        GlobalID("IssueNode", str(2**63)),
        GlobalID("IssueNode", "9" * 5000),
    ],
)
def test_get_issue_pk_invalid_id(issue_id):
    """Reject IDs of other node types and invalid database IDs."""
    with pytest.raises(GraphQLError, match="Invalid issue ID"):
        get_issue_pk(issue_id)


def test_validate_unique_mentorship_name_passes_with_filters_and_exclude():
    """Pass filters and exclude_pk to queryset lookup when no conflict exists."""
    model_class = MagicMock()
    exclude_qs = model_class.objects.filter.return_value.exclude.return_value
    exclude_qs.values_list.return_value.first.return_value = None
    program = MagicMock()

    validate_unique_mentorship_name(
        model_class,
        "Web Security",
        entity_label="Module",
        duplicate_message="Dup",
        similar_message="Sim",
        max_name_length=200,
        max_key_length=200,
        filters={"program": program},
        exclude_pk=42,
    )

    model_class.objects.filter.assert_called_once_with(
        Q(name="Web Security") | Q(key="web-security"),
        program=program,
    )
    model_class.objects.filter.return_value.exclude.assert_called_once_with(pk=42)


def test_validate_unique_mentorship_name_rejects_duplicate_and_similar():
    """Raise duplicate or similar message depending on whether matched name is identical."""
    model_class = MagicMock()
    first = model_class.objects.filter.return_value.values_list.return_value.first

    first.return_value = "Web Security"
    with pytest.raises(GraphQLError, match="Dup") as dup_err:
        validate_unique_mentorship_name(
            model_class,
            "Web Security",
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
            max_name_length=200,
            max_key_length=200,
        )
    assert dup_err.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    first.return_value = "Web-Security"
    with pytest.raises(GraphQLError, match="Sim") as sim_err:
        validate_unique_mentorship_name(
            model_class,
            "Web Security",
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
            max_name_length=200,
            max_key_length=200,
        )
    assert sim_err.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}


def test_validate_unique_mentorship_name_rejects_empty_or_oversized():
    """Reject empty-slug, oversized-name, and oversized-key inputs without querying DB."""
    model_class = MagicMock()

    with pytest.raises(GraphQLError, match="A-Z letter or 0-9 digit"):
        validate_unique_mentorship_name(
            model_class,
            "---",
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
            max_name_length=200,
            max_key_length=200,
        )

    with pytest.raises(GraphQLError, match="too long"):
        validate_unique_mentorship_name(
            model_class,
            "a" * 201,
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
            max_name_length=200,
            max_key_length=200,
        )

    with pytest.raises(GraphQLError, match="too long"):
        validate_unique_mentorship_name(
            model_class,
            "abcdef",
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
            max_name_length=200,
            max_key_length=5,
        )

    model_class.objects.filter.assert_not_called()
