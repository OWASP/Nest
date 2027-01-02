"""Client for the public OWASP website API."""

from __future__ import annotations

import logging
import time
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import requests

logger: logging.Logger = logging.getLogger(__name__)

CHAPTER_URL = "https://owasp.org/api/public/chapters/by-slug"
CHAPTERS_URL = "https://owasp.org/api/public/chapters/list"
DETAIL_DELAY = 0.25
MAX_ATTEMPTS = 4
PROJECT_URL = "https://owasp.org/api/public/projects"
PROJECTS_URL = "https://owasp.org/api/public/projects/list"


class OwaspApiClient:
    """Read public catalogs from owasp.org."""

    def __init__(
        self,
        *,
        max_pages: int = 10,
        page_limit: int = 1000,
        timeout: tuple[float, float] = (5, 30),
    ) -> None:
        """Create a client for the public website API.

        Args:
            max_pages (int): Maximum pages to read before treating the catalog as failed.
            page_limit (int): Maximum records requested per page.
            timeout (tuple[float, float]): Connect and read timeouts, in seconds.

        """
        self.max_pages = max_pages
        self.page_limit = page_limit
        self.timeout = timeout

    def list_projects(self) -> list[dict[str, Any]] | None:
        """Return every public project.

        Returns:
            list[dict[str, Any]] | None: Project records, or None when the catalog
            could not be read. None is not an empty catalog.

        """
        return self.list_pages(PROJECTS_URL, "projects")

    def list_chapters(self) -> list[dict[str, Any]] | None:
        """Return every public chapter.

        Returns:
            list[dict[str, Any]] | None: Chapter records, or None when the catalog
            could not be read. None is not an empty catalog.

        """
        return self.list_pages(CHAPTERS_URL, "chapters")

    def list_pages(self, url: str, collection: str) -> list[dict[str, Any]] | None:
        """Return every page of a public collection.

        Args:
            url (str): Collection endpoint.
            collection (str): JSON field that holds the page of records.

        Returns:
            list[dict[str, Any]] | None: Collected records, or None when any page fails.

        """
        records: list[dict[str, Any]] = []
        page_offset = 0
        previous_page: list[dict[str, Any]] | None = None
        for _ in range(self.max_pages):
            page = self.fetch_page(url, collection, page_offset)
            if page is None:
                return None
            if page == previous_page:
                logger.warning(
                    "OWASP %s page repeated at offset %s",
                    collection,
                    page_offset,
                )
                return None

            records.extend(page)
            if len(page) < self.page_limit:
                return records
            previous_page = page
            page_offset += self.page_limit

        logger.warning("OWASP %s catalog exceeded %s pages", collection, self.max_pages)
        return None

    def add_chapter_details(self, chapters: list[dict[str, Any]]) -> None:
        """Add the fields the chapter list leaves out, read from each chapter's record."""
        self.add_details(chapters, CHAPTER_URL, "chapter", ("leadership_team", "social_links"))

    def add_project_details(self, projects: list[dict[str, Any]]) -> None:
        """Add the fields the project list leaves out, read from each project's record."""
        self.add_details(
            projects, PROJECT_URL, "project", ("project_leaders", "project_links", "tags")
        )

    def add_details(
        self,
        records: list[dict[str, Any]],
        url: str,
        name: str,
        fields: tuple[str, ...],
    ) -> None:
        """Copy fields from each record's own endpoint into the catalog records.

        Fields are left out when the endpoint could not be read or does not have them.

        Args:
            records (list[dict]): Catalog records to update in place.
            url (str): Endpoint the slug is appended to.
            name (str): JSON field that holds the record.
            fields (tuple[str, ...]): Fields to copy.

        """
        for record in records:
            slug = quote(str(record.get("slug") or "").strip(), safe="")
            payload = self.fetch_json(f"{url}/{slug}", name) if slug else None
            detail = payload.get(name) if isinstance(payload, dict) else None
            if isinstance(detail, dict):
                record.update({field: detail[field] for field in fields if field in detail})
            elif payload is not None:
                logger.warning(
                    "OWASP %s record had an unexpected shape", name, extra={"slug": slug}
                )
            time.sleep(DETAIL_DELAY)

    def fetch_page(
        self,
        url: str,
        collection: str,
        page_offset: int,
    ) -> list[dict[str, Any]] | None:
        """Return one page of a collection.

        Args:
            url (str): Collection endpoint.
            collection (str): JSON field that holds the page of records.
            page_offset (int): Number of records to skip.

        Returns:
            list[dict[str, Any]] | None: The page, or None when it could not be read.

        """
        payload = self.fetch_json(
            url, collection, {"limit": self.page_limit, "offset": page_offset}
        )
        if payload is None:
            return None

        page = payload.get(collection) if isinstance(payload, dict) else None
        if not isinstance(page, list) or any(not isinstance(item, dict) for item in page):
            logger.warning("OWASP %s list had an unexpected shape", collection)
            return None

        return page

    def fetch_json(self, url: str, name: str, params: dict[str, int] | None = None) -> Any:
        """Return a parsed response, retrying when the site responds with 429.

        Args:
            url (str): Endpoint to read.
            name (str): What is being read, for log messages.
            params (dict[str, int] | None): Query parameters.

        Returns:
            Any: Parsed JSON, or None when it could not be read.

        """
        response = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = requests.get(url, params=params, timeout=self.timeout)
            except requests.exceptions.RequestException:
                logger.exception(
                    "Couldn't fetch OWASP %s", name, extra={"params": params, "url": url}
                )
                return None

            if response.status_code != HTTPStatus.TOO_MANY_REQUESTS:
                break

            if attempt < MAX_ATTEMPTS - 1:
                retry_after = response.headers.get("Retry-After")
                time.sleep(
                    int(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                )

        if response is None or response.status_code != HTTPStatus.OK:
            status_code = None if response is None else response.status_code
            logger.warning(
                "Unexpected status code %s fetching OWASP %s",
                status_code,
                name,
                extra={"params": params, "url": url},
            )
            return None

        try:
            return response.json()
        except ValueError:
            logger.exception(
                "OWASP %s response was not JSON", name, extra={"params": params, "url": url}
            )
            return None
