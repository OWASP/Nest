"""A command to reindex a search index into the configured search backend."""

from collections.abc import Callable

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.common.search.backends import MeilisearchSearchBackend
from apps.common.search.backends.base import SearchBackendError
from apps.core.utils.index import clear_index_cache
from apps.owasp.index.meilisearch import index_chapters, index_projects

INDEXERS: dict[str, Callable[[], int]] = {
    "chapters": index_chapters,
    "projects": index_projects,
}
SUPPORTED_INDEXES = tuple(INDEXERS)


class Command(BaseCommand):
    """Reindex a search index into the configured search backend."""

    help = (
        "Reindex a search index into Meilisearch. Requires SEARCH_BACKEND=meilisearch, "
        "which can be set for this command alone to build the index before the switch."
    )

    def add_arguments(self, parser) -> None:
        """Add command arguments."""
        parser.add_argument(
            "index",
            help=f"Index to reindex. Supported: {', '.join(SUPPORTED_INDEXES)}.",
        )

    def handle(self, *args, **options) -> None:
        """Reindex the requested index."""
        index_name = options["index"]

        if index_name not in INDEXERS:
            message = (
                f"Index {index_name!r} is not supported by this proof of concept. "
                f"Supported: {', '.join(SUPPORTED_INDEXES)}."
            )
            raise CommandError(message)

        if (settings.SEARCH_BACKEND or "").lower() != MeilisearchSearchBackend.name:
            message = (
                f"SEARCH_BACKEND is {settings.SEARCH_BACKEND!r}. "
                f"Set SEARCH_BACKEND={MeilisearchSearchBackend.name} "
                "to reindex into Meilisearch."
            )
            raise CommandError(message)

        self.stdout.write(f"\n Indexing {index_name} into Meilisearch...\n")
        try:
            documents_count = INDEXERS[index_name]()
        except SearchBackendError as error:
            # A run that failed part way may already have written to the index, so the
            # cached responses have to go with it rather than outlive it.
            clear_index_cache(index_name)
            message = f"Reindex of {index_name} failed: {error}"
            raise CommandError(message) from error

        # /idx/ caches responses for an hour, so a page cached before the index existed,
        # or a hit that the reindex removed, would keep being served without this.
        clear_index_cache(index_name)

        self.stdout.write(
            self.style.SUCCESS(f"\n {documents_count} documents sent to Meilisearch.\n")
        )
