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


def _make_model_class(*, max_name_length: int = 200, max_key_length: int = 200):
    model_class = MagicMock()
    fields = {
        "name": MagicMock(max_length=max_name_length),
        "key": MagicMock(max_length=max_key_length),
    }
    model_class._meta.get_field.side_effect = fields.__getitem__
    return model_class


def test_validate_unique_mentorship_name_passes_with_filters_and_exclude():
    """Pass filters and exclude_pk to queryset lookup when no conflict exists."""
    model_class = _make_model_class()
    exclude_qs = model_class.objects.filter.return_value.exclude.return_value
    exclude_qs.values_list.return_value.first.return_value = None
    program = MagicMock()

    validate_unique_mentorship_name(
        model_class,
        "Web Security",
        entity_label="Module",
        duplicate_message="Dup",
        similar_message="Sim",
        filters={"program": program},
        exclude_pk=42,
    )

    model_class.objects.filter.assert_called_once_with(
        Q(name="Web Security") | Q(key="web-security"),
        program=program,
    )
    model_class.objects.filter.return_value.exclude.assert_called_once_with(pk=42)


def test_validate_unique_mentorship_name_passes_without_exclude():
    """Skip exclude() when exclude_pk is None."""
    model_class = _make_model_class()
    model_class.objects.filter.return_value.values_list.return_value.first.return_value = None

    validate_unique_mentorship_name(
        model_class,
        "Web Security",
        entity_label="Program",
        duplicate_message="Dup",
        similar_message="Sim",
    )

    model_class.objects.filter.assert_called_once_with(
        Q(name="Web Security") | Q(key="web-security"),
    )
    model_class.objects.filter.return_value.exclude.assert_not_called()


def test_validate_unique_mentorship_name_rejects_duplicate_and_similar():
    """Raise duplicate or similar message depending on whether matched name is identical."""
    model_class = _make_model_class()
    first = model_class.objects.filter.return_value.values_list.return_value.first

    first.return_value = "Web Security"
    with pytest.raises(GraphQLError, match="Dup") as dup_err:
        validate_unique_mentorship_name(
            model_class,
            "Web Security",
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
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
        )
    assert sim_err.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}


@pytest.mark.parametrize("name", ["---", "\u0938\u0941\u0930\u0915\u094d\u0937\u093e"])
def test_validate_unique_mentorship_name_rejects_empty_or_non_ascii(name):
    """Reject empty-slug and non-ASCII names without querying the database."""
    model_class = _make_model_class()

    with pytest.raises(GraphQLError, match="A-Z letter or 0-9 digit") as err:
        validate_unique_mentorship_name(
            model_class,
            name,
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
        )

    assert err.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
    model_class.objects.filter.assert_not_called()


@pytest.mark.parametrize(
    "name",
    [
        "a" * 199 + "!" * 50,
        "\ufb03" * 70,
    ],
)
def test_validate_unique_mentorship_name_rejects_oversized_name_or_key(name):
    """Reject names exceeding name or key limits without querying the database."""
    model_class = _make_model_class(max_name_length=200, max_key_length=200)

    with pytest.raises(GraphQLError, match="Program name is too long") as err:
        validate_unique_mentorship_name(
            model_class,
            name,
            entity_label="Program",
            duplicate_message="Dup",
            similar_message="Sim",
        )

    assert err.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
    model_class.objects.filter.assert_not_called()
