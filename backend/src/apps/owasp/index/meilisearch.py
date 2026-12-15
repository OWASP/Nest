"""Meilisearch index definitions for the OWASP app."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache

from apps.common.search.backends.base import SearchBackendError
from apps.common.search.backends.meilisearch import MeilisearchSearchBackend
from apps.owasp.index.registry.chapter import ChapterIndex
from apps.owasp.index.registry.project import ProjectIndex
from apps.owasp.models.chapter import Chapter
from apps.owasp.models.project import Project

DOCUMENTS_PER_BATCH = 500
# Meilisearch only accepts alphanumeric characters, hyphens and underscores in a
# document id, and project keys may contain periods, so the model primary key is used.
PRIMARY_KEY = "id"
REINDEX_LOCK_TIMEOUT_IN_SECONDS = 900

CHAPTER_INDEX_NAME = "chapters"

# Mirrors ChapterIndex.settings, translated to Meilisearch settings. Algolia ranks
# geolocation as a ranking rule; Meilisearch has no such rule, so distance becomes a
# query-time sort that the search backend adds when a visitor location is known.
CHAPTER_INDEX_SETTINGS = {
    "searchableAttributes": [
        "idx_name",
        "idx_leaders",
        "idx_top_contributors.login",
        "idx_top_contributors.name",
        "idx_suggested_location",
        "idx_country",
        "idx_region",
        "idx_postal_code",
        "idx_tags",
    ],
    "filterableAttributes": [
        "idx_is_active",
        "idx_key",
        "idx_country",
        "idx_name",
        "idx_tags",
    ],
    "sortableAttributes": [
        # _geo must be sortable for the _geoPoint distance sort the backend adds.
        "_geo",
        "idx_created_at",
        "idx_updated_at",
    ],
    "rankingRules": [
        # An explicit sort comes first so a date sort orders every match by that date,
        # as the Algolia replicas do. It also makes the distance sort outrank typo
        # tolerance, which Algolia ranks before geolocation.
        "sort",
        "words",
        "typo",
        "proximity",
        "attributeRank",
        "wordPosition",
        "exactness",
        # ChapterIndex.settings customRanking, which Meilisearch expresses as custom
        # ranking rules after the built-in ones.
        "idx_created_at:asc",
        "idx_updated_at:desc",
    ],
    "typoTolerance": {
        "enabled": True,
        "minWordSizeForTypos": {"oneTypo": 5, "twoTypos": 9},
    },
}

PROJECT_INDEX_NAME = "projects"

# Fields the project custom ranking rules sort on. Both are null for some projects.
RANKING_RULE_FIELDS = ("idx_level_raw", "idx_health_score")

# Mirrors ProjectIndex.settings, customRanking included. Meilisearch does not reject a
# null in a custom ranking rule: it accepts the rule and pins every document carrying
# one to the end of the bucket, in both directions, which would drop a project below
# every scored one. build_project_document indexes a missing value as 0, so the two
# rules always have something to sort on.
PROJECT_INDEX_SETTINGS = {
    "searchableAttributes": [
        "idx_name",
        "idx_repositories.description",
        "idx_repositories.name",
        "idx_custom_tags",
        "idx_languages",
        "idx_tags",
        "idx_topics",
        "idx_description",
        "idx_companies",
        "idx_organizations",
        "idx_leaders",
        "idx_top_contributors.login",
        "idx_top_contributors.name",
        "idx_level",
    ],
    "filterableAttributes": [
        "idx_is_active",
        "idx_key",
        "idx_name",
        "idx_tags",
        "idx_repositories.name",
    ],
    "sortableAttributes": [
        "idx_contributors_count",
        "idx_forks_count",
        "idx_level_raw",
        "idx_name",
        "idx_stars_count",
        "idx_updated_at",
    ],
    "rankingRules": [
        # See the chapter ranking rules: an explicit sort comes first.
        "sort",
        "words",
        "typo",
        "proximity",
        "attributeRank",
        "wordPosition",
        "exactness",
        "idx_level_raw:desc",
        "idx_health_score:desc",
        "idx_stars_count:desc",
        "idx_contributors_count:desc",
        "idx_forks_count:desc",
        "idx_updated_at:desc",
    ],
    "typoTolerance": {
        "enabled": True,
        "minWordSizeForTypos": {"oneTypo": 5, "twoTypos": 9},
    },
}


def build_chapter_document(chapter: Chapter) -> dict:
    """Build a Meilisearch document from a chapter.

    Args:
        chapter (Chapter): The chapter to index.

    Returns:
        dict: The document, including the geo fields.

    """
    document = {field: getattr(chapter, field) for field in ChapterIndex.fields}
    document[PRIMARY_KEY] = str(chapter.id)

    # Algolia builds _geoloc from ChapterIndex.geo_field, the idx_geo_location
    # (lat, lng) pair, and the frontend reads _geoloc from the response. Meilisearch
    # needs the same pair under _geo to sort by distance, and rejects a whole batch
    # when a document carries an incomplete _geo, so chapters without coordinates
    # get neither field.
    latitude, longitude = chapter.idx_geo_location
    if latitude is not None and longitude is not None:
        location = {"lat": latitude, "lng": longitude}
        document["_geoloc"] = location
        document["_geo"] = location

    return document


def build_project_document(project: Project) -> dict:
    """Build a Meilisearch document from a project.

    Args:
        project (Project): The project to index.

    Returns:
        dict: The document.

    """
    document = {field: getattr(project, field) for field in ProjectIndex.fields}

    # A null in a field a custom ranking rule sorts on pins the document to the end of
    # the bucket, so the rule would stop applying to it. Production always has a health
    # score, so a missing value is indexed as the lowest rank instead of a null.
    for field in RANKING_RULE_FIELDS:
        if document.get(field) is None:
            document[field] = 0

    document[PRIMARY_KEY] = str(project.id)

    return document


def get_chapter_documents() -> list[dict]:
    """Return the documents for every indexable chapter.

    Returns:
        list: The documents to index.

    """
    # Same queryset as ChapterIndex.get_entities(). The registered Algolia index
    # instance needs a client and settings to build, which the PoC does not have.
    chapters = Chapter.active_chapters.select_related("owasp_repository")

    return [build_chapter_document(chapter) for chapter in chapters if chapter.is_indexable]


def get_project_documents() -> list[dict]:
    """Return the documents for every indexable project.

    Returns:
        list: The documents to index.

    """
    # Same queryset as ProjectIndex.get_entities(), with the same is_indexable check
    # algoliasearch-django applies through ProjectIndex.should_index.
    projects = (
        Project.objects.prefetch_related(
            "organizations",
            "repositories",
        )
        .filter(organizations__isnull=False)
        .distinct()
    )

    return [build_project_document(project) for project in projects if project.is_indexable]


def get_synonyms(index_name: str, app_name: str = "owasp") -> dict[str, list[str]]:
    """Read an index synonyms file in the format the Algolia commands use.

    The file holds one synonym group per line: ``a, b, c`` for a two-way group, and
    ``input: a, b`` for a one-way group. Meilisearch takes a map of a word to its
    synonyms, so a two-way group expands to an entry per word.

    Args:
        index_name (str): The index name, matching the file name.
        app_name (str, optional): The app the index belongs to.

    Returns:
        dict: The synonyms map, empty when the file does not exist.

    """
    file_path = Path(f"{settings.BASE_DIR}/src/apps/{app_name}/index/synonyms/{index_name}.txt")

    try:
        file_content = file_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}

    # Groups can overlap between lines, so terms are collected first and written out
    # once; assigning per line would let a later group silently drop an earlier one.
    collected: dict[str, set[str]] = {}
    for line in file_content.splitlines():
        cleaned_line = line.strip()
        if not cleaned_line or cleaned_line.startswith("#"):
            continue

        if ":" in cleaned_line:
            input_term, synonyms_str = cleaned_line.split(":", 1)
            terms = {term.strip() for term in synonyms_str.split(",") if term.strip()}
            if input_term.strip() and terms:
                collected.setdefault(input_term.strip(), set()).update(terms)
            continue

        words = {word.strip() for word in cleaned_line.split(",") if word.strip()}
        for word in words:
            collected.setdefault(word, set()).update(words - {word})

    return {word: sorted(terms) for word, terms in collected.items()}


def _configure_index(
    backend: MeilisearchSearchBackend,
    index_name: str,
    index_settings: dict[str, Any],
) -> None:
    """Apply the index settings and the synonyms of an index."""
    index_uid = backend.index_uid(index_name)

    task = backend.request("PATCH", f"/indexes/{index_uid}/settings", index_settings)
    backend.wait_for_task(task["taskUid"])

    # Sent even when empty: the settings patch leaves synonyms alone, so a deleted or
    # emptied synonyms file has to clear the ones an earlier reindex pushed.
    synonyms = get_synonyms(index_name)
    task = backend.request("PUT", f"/indexes/{index_uid}/settings/synonyms", synonyms)
    backend.wait_for_task(task["taskUid"])


def _indexed_keys(
    backend: MeilisearchSearchBackend,
    index_name: str,
) -> set[str]:
    """Return the primary keys of the documents already in an index."""
    index_uid = backend.index_uid(index_name)
    keys: set[str] = set()
    offset = 0

    while True:
        page = backend.request(
            "POST",
            f"/indexes/{index_uid}/documents/fetch",
            {"fields": [PRIMARY_KEY], "limit": DOCUMENTS_PER_BATCH, "offset": offset},
        )
        results = page.get("results") or []
        keys.update(str(result[PRIMARY_KEY]) for result in results if PRIMARY_KEY in result)

        if len(results) < DOCUMENTS_PER_BATCH:
            return keys

        offset += DOCUMENTS_PER_BATCH


def _send_documents(
    backend: MeilisearchSearchBackend,
    index_name: str,
    documents: list[dict],
) -> int:
    """Send the documents of an index in batches, then delete the ones that left it."""
    index_uid = backend.index_uid(index_name)
    indexed_keys = _indexed_keys(backend, index_name)

    for start in range(0, len(documents), DOCUMENTS_PER_BATCH):
        batch = documents[start : start + DOCUMENTS_PER_BATCH]
        task = backend.request(
            "POST",
            f"/indexes/{index_uid}/documents?primaryKey={PRIMARY_KEY}",
            batch,
        )
        backend.wait_for_task(task["taskUid"])

    # A chapter that stopped being indexable, or a deleted project, is not part of the
    # snapshot any more but its old document is still in the index and still matches
    # the frontend filters, so the keys that are gone are deleted after the upload.
    current_keys = {
        str(document[PRIMARY_KEY]) for document in documents if PRIMARY_KEY in document
    }
    stale_keys = sorted(indexed_keys - current_keys)
    if stale_keys:
        task = backend.request(
            "POST",
            f"/indexes/{index_uid}/documents/delete-batch",
            stale_keys,
        )
        backend.wait_for_task(task["taskUid"])

    return len(documents)


@contextmanager
def _reindex_lock(index_name: str):
    """Stop two reindex runs of the same index from overlapping.

    A run collects the keys already in the index, uploads its snapshot and then deletes
    the keys the snapshot does not hold. Two overlapping runs could therefore delete a
    document the newer run has just indexed, so the snapshot and the deletion happen
    under one lock per index.

    Args:
        index_name (str): The base index name.

    Raises:
        SearchBackendError: If another reindex of the same index is running.

    """
    lock_key = f"meilisearch-reindex-lock:{index_name}"
    lock_value = uuid4().hex

    if not cache.add(lock_key, lock_value, REINDEX_LOCK_TIMEOUT_IN_SECONDS):
        message = f"A reindex of {index_name} is already running."
        raise SearchBackendError(message)

    try:
        yield
    finally:
        # Only the run that still holds the lock releases it: a run that outlives the
        # timeout must not delete the lock a newer run has taken in the meantime.
        if cache.get(lock_key) == lock_value:
            cache.delete(lock_key)


def index_chapters(backend: MeilisearchSearchBackend | None = None) -> int:
    """Index every chapter into Meilisearch.

    Args:
        backend (MeilisearchSearchBackend, optional): The backend to use.

    Returns:
        int: The number of documents sent.

    """
    backend = backend or MeilisearchSearchBackend()

    with _reindex_lock(CHAPTER_INDEX_NAME):
        _configure_index(backend, CHAPTER_INDEX_NAME, CHAPTER_INDEX_SETTINGS)

        return _send_documents(backend, CHAPTER_INDEX_NAME, get_chapter_documents())


def index_projects(backend: MeilisearchSearchBackend | None = None) -> int:
    """Index every project into Meilisearch.

    Args:
        backend (MeilisearchSearchBackend, optional): The backend to use.

    Returns:
        int: The number of documents sent.

    """
    backend = backend or MeilisearchSearchBackend()

    with _reindex_lock(PROJECT_INDEX_NAME):
        _configure_index(backend, PROJECT_INDEX_NAME, PROJECT_INDEX_SETTINGS)

        return _send_documents(backend, PROJECT_INDEX_NAME, get_project_documents())
