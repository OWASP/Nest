"""Translate Algolia index names, facet filters and sort options for other engines."""

from __future__ import annotations

import re

SORT_ORDERS = ("asc", "desc")
# The facet values that reach this pattern are plain ASCII numbers, so the digit class
# stays ASCII rather than picking up the other Unicode digits \d matches by default.
NUMERIC_RE = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$", re.ASCII)
# Facet attributes are document field names. Anything else would end up inside the
# filter expression, so the shape is checked before the expression is built.
ATTRIBUTE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")

# Sort keys the frontend sends, per index, taken from
# frontend/src/utils/sortingOptions.ts. Each one maps to an ``idx_`` document field.
SORTABLE_FIELDS = {
    "chapters": ("created_at", "updated_at"),
    "projects": (
        "contributors_count",
        "forks_count",
        "level_raw",
        "name",
        "stars_count",
        "updated_at",
    ),
}


def split_index_name(index_name: str) -> tuple[str, str | None, str | None]:
    """Split a possibly sort-suffixed index name into its parts.

    The frontend asks for ``chapters_created_at_asc`` when a sort is selected, which
    Algolia serves from a replica index. Other engines sort at query time, so they
    need the base index and the field to sort on.

    Args:
        index_name (str): The index name as sent by the frontend.

    Returns:
        tuple: base index name, sort field and sort order (both None when unsorted).

    """
    for base_index, fields in SORTABLE_FIELDS.items():
        for field in fields:
            for order in SORT_ORDERS:
                if index_name == f"{base_index}_{field}_{order}":
                    return base_index, field, order

    return index_name, None, None


def to_document_field(sort_field: str) -> str:
    """Return the document field a frontend sort key refers to."""
    return f"idx_{sort_field}"


def facet_filters_to_filter(facet_filters: list | None) -> str | None:
    """Convert Algolia facet filters into a Meilisearch filter expression.

    Algolia takes a list of strings (``"field:value"``) and nested lists, where a
    nested list means "any of these". Meilisearch takes a single expression string.

    Args:
        facet_filters (list): The facet filters as sent by the frontend.

    Returns:
        str: The filter expression, or None when there is nothing to filter on.

    """
    if not facet_filters or not isinstance(facet_filters, list | tuple):
        return None

    groups = []
    for entry in facet_filters:
        if isinstance(entry, str):
            if condition := _condition(entry):
                groups.append(condition)
        elif isinstance(entry, list | tuple):
            conditions = [
                condition
                for item in entry
                if isinstance(item, str) and (condition := _condition(item))
            ]
            if len(conditions) == 1:
                groups.append(conditions[0])
            elif conditions:
                groups.append(f"({' OR '.join(conditions)})")

    return " AND ".join(groups) if groups else None


def _condition(expression: str) -> str | None:
    """Convert a single ``field:value`` facet filter into a filter condition."""
    attribute, separator, value = expression.partition(":")
    attribute = attribute.strip()
    value = value.strip()

    if not separator or not ATTRIBUTE_RE.match(attribute):
        return None

    # Algolia reads a leading minus as "not this value". An escaped minus is a literal
    # one, and keeps the equality comparison.
    if value.startswith("\\-"):
        return f"{attribute} = {_literal(value[1:])}"

    if value.startswith("-"):
        return f"{attribute} != {_literal(value[1:])}"

    return f"{attribute} = {_literal(value)}"


def _literal(value: str) -> str:
    """Render a facet filter value as a filter literal."""
    if value.lower() in {"true", "false"}:
        return value.lower()

    if NUMERIC_RE.match(value):
        return value

    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
