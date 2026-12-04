"""OWASP app chapter search backed by the database (PostgreSQL pg_trgm)."""

from __future__ import annotations

import math
from functools import reduce
from operator import or_
from typing import Any

from django.contrib.postgres.search import TrigramSimilarity, TrigramWordSimilarity
from django.db.models import (
    Case,
    F,
    FloatField,
    Q,
    Sum,
    TextField,
    Value,
    When,
    Window,
)
from django.db.models.functions import (
    ACos,
    Cast,
    Coalesce,
    Cos,
    Greatest,
    Least,
    Radians,
    RowNumber,
    Sin,
)

from apps.github.models.repository_contributor import RepositoryContributor
from apps.owasp.models.chapter import Chapter

EARTH_RADIUS_KM = 6371.0
TOP_CONTRIBUTORS_LIMIT = 15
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


def facet_filter_to_q(facet_filter) -> Q | None:
    """Convert one `attribute:value` facet filter to a Q object.

    Args:
        facet_filter: The facet filter, e.g. "idx_country:India".

    Returns:
        Q | None: The condition, or None for an unsupported or malformed filter.

    """
    if not isinstance(facet_filter, str) or ":" not in facet_filter:
        return None

    attribute, _, value = facet_filter.partition(":")
    if attribute == "idx_is_active":
        return Q(is_active=value.lower() == "true")
    if attribute == "idx_country":
        return Q(country=value)
    return None


def apply_facet_filters(queryset, facet_filters: list | None):
    """Apply the Algolia style `attribute:value` facet filters.

    Only `idx_is_active` and `idx_country` are supported. Any other filter is ignored.
    A nested list is an OR group, as in Algolia.

    Args:
        queryset: The chapters queryset.
        facet_filters (list, optional): The facet filters, e.g. ["idx_country:India"] or
            [["idx_country:India", "idx_country:Germany"]].

    Returns:
        The filtered queryset.

    """
    for facet_filter in facet_filters or []:
        group = facet_filter if isinstance(facet_filter, list) else [facet_filter]
        conditions = [q for q in map(facet_filter_to_q, group) if q is not None]
        if conditions:
            queryset = queryset.filter(reduce(or_, conditions))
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

    def raw_score(field: str):
        word_similarity = TrigramWordSimilarity(query, field)
        exact = Case(
            When(**{f"{field}__icontains": query}, then=Value(1.0)),
            default=Value(0.0),
            output_field=FloatField(),
        )
        return Greatest(exact, word_similarity, TrigramSimilarity(field, query))

    weighted_fields = (
        ("name", NAME_WEIGHT),
        ("suggested_location", LOCATION_WEIGHT),
        ("country", LOCATION_WEIGHT),
        ("region", LOCATION_WEIGHT),
        ("postal_code", LOCATION_WEIGHT),
        ("leaders_text", PEOPLE_AND_TAG_WEIGHT),
        ("tags_text", PEOPLE_AND_TAG_WEIGHT),
    )
    raw_scores = [(raw_score(field), weight) for field, weight in weighted_fields]

    queryset = queryset.annotate(
        match_score=Greatest(*(score for score, _ in raw_scores)),
        relevance=Greatest(*(score * Value(weight) for score, weight in raw_scores)),
    )
    return queryset.filter(match_score__gte=SIMILARITY_THRESHOLD)


def get_top_contributors_by_repository(repository_ids: list[int]) -> dict[int, list[dict]]:
    """Load the top contributors of several repositories with one query.

    Args:
        repository_ids (list[int]): The repository ids.

    Returns:
        dict: The top contributors keyed by repository id, in the same shape that
            `RepositoryContributor.get_top_contributors` returns.

    """
    if not repository_ids:
        return {}

    rows = (
        RepositoryContributor.objects.by_humans()
        .to_community_repositories()
        .filter(repository_id__in=repository_ids)
        .values("repository_id", "user__avatar_url", "user__login", "user__name")
        .annotate(total_contributions=Sum("contributions_count"))
        .annotate(
            rank=Window(
                expression=RowNumber(),
                partition_by=F("repository_id"),
                order_by=F("total_contributions").desc(),
            )
        )
        .filter(rank__lte=TOP_CONTRIBUTORS_LIMIT)
        .order_by("repository_id", "rank")
    )
    result: dict[int, list[dict]] = {}
    for row in rows:
        result.setdefault(row["repository_id"], []).append(
            {
                "avatar_url": row["user__avatar_url"],
                "contributions_count": row["total_contributions"],
                "id": row["user__login"],
                "login": row["user__login"],
                "name": row["user__name"],
            }
        )
    return result


def build_hit(chapter: Chapter, *, top_contributors: list[dict]) -> dict[str, Any]:
    """Build a search hit shaped like the Algolia chapters hit.

    Args:
        chapter (Chapter): The chapter.
        top_contributors (list): The chapter's top contributors.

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
        "idx_top_contributors": top_contributors,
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

    queryset = queryset.annotate(
        effective_created_at=Coalesce("created_at", "owasp_repository__created_at"),
        effective_updated_at=Coalesce("updated_at", "owasp_repository__updated_at"),
    )

    query = (query or "").strip()
    if query:
        queryset = annotate_relevance(queryset, query)

    if order_by:
        # Sorted replicas rank by their date only, the query just filters.
        direction = "-" if order_by.startswith("-") else ""
        ordering = [f"{direction}effective_{order_by.removeprefix('-')}"]
    else:
        ordering = ["-relevance"] if query else []
        if around:
            queryset = annotate_distance(queryset, *around)
            ordering.append("distance_km")
        ordering.extend(["effective_created_at", "-effective_updated_at"])
    ordering.append("key")

    queryset = queryset.order_by(*ordering)

    total = queryset.count()
    offset = (page - 1) * hits_per_page
    chapters = list(queryset[offset : offset + hits_per_page])
    top_contributors = get_top_contributors_by_repository(
        [c.owasp_repository_id for c in chapters if c.owasp_repository_id]
    )

    return {
        "hits": [
            build_hit(
                chapter,
                top_contributors=top_contributors.get(chapter.owasp_repository_id, []),
            )
            for chapter in chapters
        ],
        "nbPages": math.ceil(total / hits_per_page) if hits_per_page else 0,
    }
