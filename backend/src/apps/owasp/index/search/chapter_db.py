"""OWASP app chapter search backed by the database (PostgreSQL pg_trgm)."""

from __future__ import annotations

import math
from typing import Any

from django.contrib.postgres.search import TrigramSimilarity, TrigramWordSimilarity
from django.db.models import (
    Case,
    F,
    FloatField,
    TextField,
    Value,
    When,
)
from django.db.models.functions import ACos, Cast, Cos, Greatest, Least, Radians, Sin

from apps.owasp.models.chapter import Chapter

EARTH_RADIUS_KM = 6371.0
MAX_HITS_WITH_TOP_CONTRIBUTORS = 100
SIMILARITY_THRESHOLD = 0.3
SORT_FIELDS = {"created_at": "created_at", "updated_at": "updated_at"}

NAME_WEIGHT = 1.0
LOCATION_WEIGHT = 0.6
PEOPLE_AND_TAG_WEIGHT = 0.4


def parse_index_name(index_name: str) -> tuple[str, str | None]:
    """Split a chapters index name into its sort field and direction.

    Args:
        index_name (str): "chapters" or a replica name such as "chapters_created_at_desc".

    Returns:
        tuple: The base index name and the order-by expression of the replica (None for the
            main index).

    """
    base, _, suffix = index_name.partition("_")
    for field, column in SORT_FIELDS.items():
        for direction in ("asc", "desc"):
            if suffix == f"{field}_{direction}":
                return base, f"{'-' if direction == 'desc' else ''}{column}"
    return index_name, None


def apply_facet_filters(queryset, facet_filters: list[str] | None):
    """Apply the Algolia style `attribute:value` facet filters the chapters page sends.

    Only `idx_is_active` and `idx_country` are supported. Any other filter is ignored.

    Args:
        queryset: The chapters queryset.
        facet_filters (list[str], optional): The facet filters, e.g. ["idx_country:India"].

    Returns:
        The filtered queryset.

    """
    for facet_filter in facet_filters or []:
        if not isinstance(facet_filter, str) or ":" not in facet_filter:
            continue
        attribute, _, value = facet_filter.partition(":")
        if attribute == "idx_is_active":
            queryset = queryset.filter(is_active=value.lower() == "true")
        elif attribute == "idx_country":
            queryset = queryset.filter(country=value)
    return queryset


def annotate_distance(queryset, latitude: float, longitude: float):
    """Annotate the distance in kilometers from a point (spherical law of cosines).

    Args:
        queryset: The chapters queryset.
        latitude (float): Latitude of the point.
        longitude (float): Longitude of the point.

    Returns:
        The queryset with a `distance_km` annotation.

    """
    cosine = Cos(Radians(Value(latitude))) * Cos(Radians(F("latitude"))) * Cos(
        Radians(F("longitude")) - Radians(Value(longitude))
    ) + Sin(Radians(Value(latitude))) * Sin(Radians(F("latitude")))

    return queryset.annotate(
        distance_km=ACos(Least(Value(1.0), Greatest(Value(-1.0), cosine))) * Value(EARTH_RADIUS_KM)
    )


def annotate_relevance(queryset, query: str):
    """Filter by the query and annotate a relevance score.

    A chapter matches when the query is a substring of, or similar to, its name, location,
    leaders or tags. Name matches rank above location matches, which rank above the rest.

    Args:
        queryset: The chapters queryset.
        query (str): The search query.

    Returns:
        The filtered queryset with a `relevance` annotation.

    """
    queryset = queryset.annotate(
        leaders_text=Cast("leaders_raw", TextField()),
        tags_text=Cast("tags", TextField()),
    )

    def contains_or_similar(field: str, weight: float):
        word_similarity = TrigramWordSimilarity(query, field)
        exact = Case(
            When(**{f"{field}__icontains": query}, then=Value(1.0)),
            default=Value(0.0),
            output_field=FloatField(),
        )
        return Greatest(exact, word_similarity, TrigramSimilarity(field, query)) * Value(weight)

    location_scores = [
        contains_or_similar(field, LOCATION_WEIGHT)
        for field in ("suggested_location", "country", "region", "postal_code")
    ]
    people_and_tag_scores = [
        Case(
            When(**{f"{field}__icontains": query}, then=Value(PEOPLE_AND_TAG_WEIGHT)),
            default=Value(0.0),
            output_field=FloatField(),
        )
        for field in ("leaders_text", "tags_text")
    ]

    queryset = queryset.annotate(
        relevance=Greatest(
            contains_or_similar("name", NAME_WEIGHT),
            *location_scores,
            *people_and_tag_scores,
        )
    )
    return queryset.filter(relevance__gte=SIMILARITY_THRESHOLD)


def build_hit(chapter: Chapter, *, include_top_contributors: bool) -> dict[str, Any]:
    """Build a search hit shaped like the Algolia chapters hit.

    Args:
        chapter (Chapter): The chapter.
        include_top_contributors (bool): Whether to look up the chapter's top contributors.

    Returns:
        dict: The hit.

    """
    return {
        "_geoloc": {"lat": chapter.latitude, "lng": chapter.longitude},
        "idx_country": chapter.idx_country,
        "idx_created_at": chapter.idx_created_at,
        "idx_is_active": chapter.idx_is_active,
        "idx_key": chapter.idx_key,
        "idx_leaders": chapter.idx_leaders,
        "idx_name": chapter.idx_name,
        "idx_region": chapter.idx_region,
        "idx_related_urls": chapter.idx_related_urls,
        "idx_suggested_location": chapter.idx_suggested_location,
        "idx_summary": chapter.idx_summary,
        "idx_tags": chapter.idx_tags,
        "idx_top_contributors": (chapter.idx_top_contributors if include_top_contributors else []),
        "idx_updated_at": chapter.idx_updated_at,
        "idx_url": chapter.idx_url,
    }


def search_chapters(
    query: str = "",
    *,
    around: tuple[float, float] | None = None,
    facet_filters: list[str] | None = None,
    hits_per_page: int = 25,
    order_by: str | None = None,
    page: int = 1,
) -> dict[str, Any]:
    """Search chapters in the database.

    Mirrors what the Algolia chapters index returns for the /idx/ endpoint: chapters that have
    coordinates, hits with `idx_*` attributes and `_geoloc`, and the number of pages.

    Args:
        query (str, optional): The search query. Empty returns all chapters.
        around (tuple, optional): (latitude, longitude) to sort by distance from.
        facet_filters (list[str], optional): Facet filters, see `apply_facet_filters`.
        hits_per_page (int, optional): Number of hits per page.
        order_by (str, optional): Order-by expression for sorted replicas, e.g. "-created_at".
        page (int, optional): One-based page number.

    Returns:
        dict: The hits and the number of pages.

    """
    queryset = Chapter.objects.select_related("owasp_repository").filter(
        latitude__isnull=False,
        longitude__isnull=False,
    )
    queryset = apply_facet_filters(queryset, facet_filters)

    query = (query or "").strip()
    ordering: list[str] = []
    if query:
        queryset = annotate_relevance(queryset, query)
        ordering.append("-relevance")

    if order_by:
        ordering.append(order_by)
    else:
        if around:
            queryset = annotate_distance(queryset, *around)
            ordering.append("distance_km")
        ordering.extend(["created_at", "-updated_at"])
    ordering.append("key")

    queryset = queryset.order_by(*ordering)

    total = queryset.count()
    offset = (page - 1) * hits_per_page
    chapters = queryset[offset : offset + hits_per_page]
    include_top_contributors = hits_per_page <= MAX_HITS_WITH_TOP_CONTRIBUTORS

    return {
        "hits": [
            build_hit(chapter, include_top_contributors=include_top_contributors)
            for chapter in chapters
        ],
        "nbPages": math.ceil(total / hits_per_page) if hits_per_page else 0,
    }
