"""Meilisearch index definitions for the OWASP app."""

from __future__ import annotations

import logging
import threading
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

logger = logging.getLogger(__name__)

DOCUMENTS_PER_BATCH = 500
# Meilisearch only accepts alphanumeric characters, hyphens and underscores in a
# document id, and project keys may contain periods, so the model primary key is used.
PRIMARY_KEY = "id"
REINDEX_LOCK_TIMEOUT_IN_SECONDS = 900
REINDEX_LOCK_RENEW_IN_SECONDS = REINDEX_LOCK_TIMEOUT_IN_SECONDS / 3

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
        # Algolia ranks chapters typo, geo, words, ..., so the distance sort has to sit
        # right after typo tolerance rather than first: at the top of the list it would
        # outrank every relevance rule, and a visitor would see the nearest chapters
        # ahead of the ones that actually match. An explicit date sort applies in the
        # same slot, which is what the Algolia replicas do for an empty query.
        "typo",
        "sort",
        "words",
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
        "minWordSizeForTypos": {"oneTypo": 4, "twoTypos": 8},
    },
}

PROJECT_INDEX_NAME = "projects"

# Algolia keeps one replica per sort option, each ranked on its sort field alone
# (apps/owasp/index/registry/chapter.py and project.py). Meilisearch has no replicas,
# so every one of them becomes an index of its own holding the same documents.
CHAPTER_SORT_REPLICAS = (
    "created_at_asc",
    "created_at_desc",
    "updated_at_asc",
    "updated_at_desc",
)
PROJECT_SORT_REPLICAS = (
    "contributors_count_asc",
    "contributors_count_desc",
    "forks_count_asc",
    "forks_count_desc",
    "level_raw_asc",
    "level_raw_desc",
    "name_asc",
    "name_desc",
    "stars_count_asc",
    "stars_count_desc",
    "updated_at_asc",
    "updated_at_desc",
)
# A sorted index ranks on its sort alone, the way a replica does: no relevance rules
# sit in front of it, so a sorted request comes back in strict sort order across every
# match instead of being grouped by typo count first.
SORTED_INDEX_RANKING_RULES = ["sort"]

# Mirrors ProjectIndex.settings, customRanking included. Meilisearch does not reject a
# null in a custom ranking rule: it accepts the rule and pins every document carrying
# one to the end of the bucket, in both directions, which is where Algolia puts a
# missing value as well. Documents keep their nulls, so a project without a level still
# sorts last in level_raw_asc instead of ahead of every real level.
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
        "minWordSizeForTypos": {"oneTypo": 4, "twoTypos": 8},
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


def sorted_index_name(index_name: str, replica: str) -> str:
    """Return the index name of one sorted index.

    The name matches what the frontend asks for, ``chapters_created_at_desc``, so a
    sorted request resolves to its own index without another lookup.

    Args:
        index_name (str): The base index name.
        replica (str): The sort option, such as ``created_at_desc``.

    Returns:
        str: The index name.

    """
    return f"{index_name}_{replica}"


def get_sorted_index_settings(index_settings: dict[str, Any]) -> dict[str, Any]:
    """Return the settings of a sorted index: the base settings, ranked on sort alone."""
    return {**index_settings, "rankingRules": list(SORTED_INDEX_RANKING_RULES)}


def _index_sorted_indexes(
    backend: MeilisearchSearchBackend,
    index_name: str,
    index_settings: dict[str, Any],
    replicas: tuple[str, ...],
    documents: list[dict],
    *,
    lock: _ReindexLock,
) -> None:
    """Write every sorted index of an index, from the documents already in memory."""
    sorted_settings = get_sorted_index_settings(index_settings)

    for replica in replicas:
        lock.ensure_owned()
        name = sorted_index_name(index_name, replica)
        _configure_index(backend, name, sorted_settings, synonyms_index_name=index_name)
        _send_documents(backend, name, documents, lock)


def _configure_index(
    backend: MeilisearchSearchBackend,
    index_name: str,
    index_settings: dict[str, Any],
    synonyms_index_name: str | None = None,
) -> None:
    """Apply the index settings and the synonyms of an index.

    A sorted index is configured with the synonyms of its base index: synonyms describe
    the documents, not the order they come back in, and an Algolia replica inherits them
    for the same reason. Deriving them from the sorted name would look for a synonyms
    file that does not exist and quietly leave the index without any.

    Args:
        backend (MeilisearchSearchBackend): The backend to configure the index through.
        index_name (str): The index to configure.
        index_settings (dict): The settings to apply.
        synonyms_index_name (str | None): The index whose synonyms file to read, when it
            is not the index being configured.

    """
    index_uid = backend.index_uid(index_name)

    task = backend.update_settings(index_uid, index_settings)
    backend.wait_for_task(task.task_uid)

    # Sent even when empty: the settings patch leaves synonyms alone, so a deleted or
    # emptied synonyms file has to clear the ones an earlier reindex pushed.
    synonyms = get_synonyms(synonyms_index_name or index_name)
    task = backend.update_synonyms(index_uid, synonyms)
    backend.wait_for_task(task.task_uid)


def _indexed_keys(
    backend: MeilisearchSearchBackend,
    index_name: str,
) -> set[str]:
    """Return the primary keys of the documents already in an index."""
    return backend.get_document_keys(backend.index_uid(index_name), DOCUMENTS_PER_BATCH)


def _send_documents(
    backend: MeilisearchSearchBackend,
    index_name: str,
    documents: list[dict],
    lock: _ReindexLock,
) -> int:
    """Send the documents of an index in batches, then delete the ones that left it."""
    index_uid = backend.index_uid(index_name)
    indexed_keys = _indexed_keys(backend, index_name)

    for start in range(0, len(documents), DOCUMENTS_PER_BATCH):
        lock.ensure_owned()
        batch = documents[start : start + DOCUMENTS_PER_BATCH]
        task = backend.add_documents(index_uid, batch)
        backend.wait_for_task(task.task_uid)

    # A chapter that stopped being indexable, or a deleted project, is not part of the
    # snapshot any more but its old document is still in the index and still matches
    # the frontend filters, so the keys that are gone are deleted after the upload.
    current_keys = {
        str(document[PRIMARY_KEY]) for document in documents if PRIMARY_KEY in document
    }
    stale_keys = sorted(indexed_keys - current_keys)
    if stale_keys:
        lock.ensure_owned()
        task = backend.delete_documents(index_uid, stale_keys)
        backend.wait_for_task(task.task_uid)

    return len(documents)


class _ReindexLock:
    """The lock a reindex holds, and whether it still holds it.

    The renewal thread marks the lock lost when it can no longer prove ownership, and the
    reindex asks before every write: a run that lost the lock has to stop, because the
    run that took it over will delete the documents its own snapshot does not hold.
    """

    def __init__(self, index_name: str) -> None:
        """Create the lock for an index.

        Args:
            index_name (str): The base index name.

        """
        self.index_name = index_name
        self.key = f"meilisearch-reindex-lock:{index_name}"
        self.value = uuid4().hex
        self.lost = threading.Event()

    def ensure_owned(self) -> None:
        """Stop the run when the lock is no longer held.

        Raises:
            SearchBackendError: If the lock was lost.

        """
        if self.lost.is_set():
            message = f"The reindex of {self.index_name} lost its lock, so it stopped."
            raise SearchBackendError(message)


@contextmanager
def _reindex_lock(index_name: str):
    """Stop two reindex runs of the same index from overlapping.

    A run collects the keys already in the index, uploads its snapshot and then deletes
    the keys the snapshot does not hold. Two overlapping runs could therefore delete a
    document the newer run has just indexed, so the snapshot and the deletion happen
    under one lock per index.

    Args:
        index_name (str): The base index name.

    Yields:
        _ReindexLock: The lock, which the run checks before every write.

    Raises:
        SearchBackendError: If another reindex of the same index is running.

    """
    lock = _ReindexLock(index_name)

    if not cache.add(lock.key, lock.value, REINDEX_LOCK_TIMEOUT_IN_SECONDS):
        message = f"A reindex of {index_name} is already running."
        raise SearchBackendError(message)

    # Renewed for as long as the run is alive. A lock that quietly expired would let a
    # second run start, and the two would then delete each other's documents, because
    # each removes the keys its own snapshot does not hold.
    stop_renewing = threading.Event()

    def renew() -> None:
        while not stop_renewing.wait(REINDEX_LOCK_RENEW_IN_SECONDS):
            try:
                if cache.get(lock.key) != lock.value:
                    lock.lost.set()
                    return

                cache.touch(lock.key, REINDEX_LOCK_TIMEOUT_IN_SECONDS)
            except Exception:  # a broken cache must stop the run, not the thread
                logger.exception("Could not renew the reindex lock for %s.", index_name)
                lock.lost.set()
                return

    renewer = threading.Thread(target=renew, daemon=True)
    renewer.start()

    try:
        yield lock
    finally:
        stop_renewing.set()
        renewer.join(timeout=1)
        try:
            # Only the run that still holds the lock releases it: a run that lost it must
            # not delete the lock a newer run has taken in the meantime. A cache failure
            # here must not replace whatever the run itself raised, so it is logged and
            # the lock is left to expire.
            if cache.get(lock.key) == lock.value:
                cache.delete(lock.key)
        except Exception:  # a broken cache must not mask the run's own outcome
            logger.exception("Could not release the reindex lock for %s.", index_name)


def index_chapters(backend: MeilisearchSearchBackend | None = None) -> int:
    """Index every chapter into Meilisearch.

    Args:
        backend (MeilisearchSearchBackend, optional): The backend to use.

    Returns:
        int: The number of documents sent.

    """
    backend = backend or MeilisearchSearchBackend()

    with _reindex_lock(CHAPTER_INDEX_NAME) as lock:
        documents = get_chapter_documents()
        _configure_index(backend, CHAPTER_INDEX_NAME, CHAPTER_INDEX_SETTINGS)
        count = _send_documents(backend, CHAPTER_INDEX_NAME, documents, lock)

        _index_sorted_indexes(
            backend,
            CHAPTER_INDEX_NAME,
            CHAPTER_INDEX_SETTINGS,
            CHAPTER_SORT_REPLICAS,
            documents,
            lock=lock,
        )

        return count


def index_projects(backend: MeilisearchSearchBackend | None = None) -> int:
    """Index every project into Meilisearch.

    Args:
        backend (MeilisearchSearchBackend, optional): The backend to use.

    Returns:
        int: The number of documents sent.

    """
    backend = backend or MeilisearchSearchBackend()

    with _reindex_lock(PROJECT_INDEX_NAME) as lock:
        documents = get_project_documents()
        _configure_index(backend, PROJECT_INDEX_NAME, PROJECT_INDEX_SETTINGS)
        count = _send_documents(backend, PROJECT_INDEX_NAME, documents, lock)

        _index_sorted_indexes(
            backend,
            PROJECT_INDEX_NAME,
            PROJECT_INDEX_SETTINGS,
            PROJECT_SORT_REPLICAS,
            documents,
            lock=lock,
        )

        return count
