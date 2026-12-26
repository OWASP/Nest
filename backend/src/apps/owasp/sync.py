"""Helpers for syncing OWASP website data."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import unquote, urljoin, urlparse

import requests
from lxml import etree, html
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

if TYPE_CHECKING:
    from lxml.html import HtmlElement

    from apps.owasp.models.common import RepositoryBasedEntityModel

logger: logging.Logger = logging.getLogger(__name__)

HEADER_FOOTER_NAV_TAGS = frozenset({"footer", "header", "nav"})
LEADER_SECTION_NAMES = frozenset({"Chapter Leaders", "Project Leaders"})
MAX_RETRIES = 3
TIMEOUT = 5, 10


class OwaspSync:
    """Read an OWASP website page during sync."""

    @staticmethod
    def apply_leaders(
        entity: RepositoryBasedEntityModel,
        leaders: dict[str, str | None] | None,
    ) -> None:
        """Store leaders found during sync.

        ``None`` means the leaders are unknown and keeps the stored ones. A dict is the
        full current list, so an empty one shows no leaders. Entries that are no longer
        listed keep their approval, which is managed manually in the admin.

        Args:
            entity (RepositoryBasedEntityModel): Project, chapter, or committee to update.
            leaders (dict[str, str | None] | None): Leader name to email, or None.

        """
        if leaders is None:
            logger.debug("Leaders are unknown; leaving stored leaders unchanged")
            return

        entity.leaders_raw = list(leaders)
        entity.sync_leaders(leaders)

    @staticmethod
    def leaders_from_record(record: dict[str, Any], field: str) -> dict[str, str | None] | None:
        """Return leader names mapped to emails from an owasp.org API record.

        Major contributors are listed with the leaders on owasp.org but are not leaders.

        Args:
            record (dict[str, Any]): Project or chapter record.
            field (str): Field that holds the leaders.

        Returns:
            dict[str, str | None] | None: Leader name to email, empty when the record
            lists no leaders. None when the field is missing or malformed, or when none
            of the listed leaders has a name.

        """
        if field not in record:
            return None

        # The API returns null for a project without leaders.
        members = [] if record[field] is None else record[field]
        if not isinstance(members, list) or any(not isinstance(item, dict) for item in members):
            logger.warning("OWASP %s had an unexpected shape", field)
            return None

        listed = [item for item in members if item.get("leader_type") != "major_contributor"]
        leaders = {
            name: (str(member.get("contact") or "").strip() or None)
            for member in listed
            if (name := str(member.get("name") or "").strip())
        }
        if listed and not leaders:
            logger.warning("OWASP %s had no usable names", field)
            return None

        return leaders

    @staticmethod
    def links_from_record(record: dict[str, Any], field: str) -> set[str] | None:
        """Return link URLs from an owasp.org API record.

        Args:
            record (dict[str, Any]): Project or chapter record.
            field (str): Field that holds the links.

        Returns:
            set[str] | None: Link URLs, empty when the record lists no links. None when
            the field is missing or malformed, or when none of the links has a URL.

        """
        if field not in record:
            return None

        links = [] if record[field] is None else record[field]
        if not isinstance(links, list) or any(not isinstance(item, dict) for item in links):
            logger.warning("OWASP %s had an unexpected shape", field)
            return None

        urls = {url for link in links if isinstance(url := link.get("url"), str) and url.strip()}
        if links and not urls:
            logger.warning("OWASP %s had no usable URLs", field)
            return None

        return urls

    @staticmethod
    def email_from_mailto(href: str) -> str | None:
        """Return the address from a mailto link."""
        address = unquote(href.removeprefix("mailto:")).split("?", 1)[0].strip()
        return address or None

    @staticmethod
    def host_matches(netloc: str, domain: str) -> bool:
        """Return whether a host is the domain or a subdomain of it."""
        host = netloc.lower().split(":", 1)[0]
        return host == domain or host.endswith(f".{domain}")

    @staticmethod
    def in_header_footer_or_nav(element: HtmlElement) -> bool:
        """Return whether an element sits in the site header, footer, or navigation."""
        return any(ancestor.tag in HEADER_FOOTER_NAV_TAGS for ancestor in element.iterancestors())

    @staticmethod
    def leader_section(page_tree: HtmlElement) -> HtmlElement | None:
        """Return the element that contains the leader cards."""
        for heading in page_tree.xpath("//h2|//h3"):
            if OwaspSync.normalized_text(heading) in LEADER_SECTION_NAMES:
                return heading.getparent()
        return None

    @staticmethod
    def normalized_text(element: HtmlElement) -> str:
        """Return collapsed text content."""
        return " ".join(element.text_content().split())

    @staticmethod
    def page_url(kind: Literal["chapter", "committee", "project"], nest_key: str) -> str:
        """Return the public page URL for a project, chapter, or committee.

        Args:
            kind (Literal["chapter", "committee", "project"]): Entity whose page to open.
            nest_key (str): Entity key used in the public URL.

        Returns:
            str: Absolute owasp.org URL.

        """
        paths = {
            "chapter": f"chapters/{nest_key}",
            "committee": f"groups/{nest_key}-committee",
            "project": f"projects/{nest_key}",
        }
        return f"https://owasp.org/{paths[kind]}"

    def __init__(self, url: bytes | str) -> None:
        """Fetch an OWASP website page."""
        self.page_tree = None
        self.is_request_failed = False

        http_adapter = HTTPAdapter(
            max_retries=Retry(
                backoff_factor=1,
                raise_on_status=False,
                status_forcelist=(429, 500, 502, 503, 504),
                total=MAX_RETRIES,
            )
        )
        self.session = requests.Session()
        self.session.mount("http://", http_adapter)  # NOSONAR
        self.session.mount("https://", http_adapter)

        try:
            page_response = self.session.get(url, timeout=TIMEOUT)
        except requests.exceptions.RequestException:
            logger.exception("Request failed", extra={"url": url})
            self.is_request_failed = True
            return

        if page_response.status_code in {HTTPStatus.GONE, HTTPStatus.NOT_FOUND}:
            return

        if page_response.status_code != HTTPStatus.OK:
            logger.warning("Unexpected status code %s for %s", page_response.status_code, url)
            self.is_request_failed = True
            return

        try:
            self.page_tree = html.fromstring(page_response.content)
        except etree.ParserError:
            logger.exception("Failed to parse page", extra={"url": url})
            self.is_request_failed = True
            return

    def get_leaders(self) -> dict[str, str | None]:
        """Return leader names mapped to email addresses.

        An empty dict means the page has no leader cards. Callers must leave stored
        leaders unchanged in that case.

        Returns:
            dict[str, str | None]: Leader name to email. The email is None when the
            card has a name and no mailto link.

        """
        if self.page_tree is None:
            return {}

        section = self.leader_section(self.page_tree)
        if section is None:
            return {}

        leaders: dict[str, str | None] = {}
        for heading in section.xpath(".//h3|.//h4"):
            name = self.normalized_text(heading)
            if not name or name in LEADER_SECTION_NAMES or name in leaders:
                continue

            email = None
            for href in heading.getparent().xpath(".//a[starts-with(@href, 'mailto:')]/@href"):
                email = self.email_from_mailto(href)
                if email:
                    break
            leaders[name] = email

        return leaders

    def get_urls(self, domain: str | None = None) -> set[str]:
        """Return absolute URLs from the page body.

        Header, footer, and navigation links are skipped. An empty set means the page
        body had no matching links.

        Args:
            domain (str | None): Optional host filter, such as ``github.com``.

        Returns:
            set[str]: Matching absolute http and https URLs.

        """
        if self.page_tree is None:
            return set()

        urls: set[str] = set()
        for anchor in self.page_tree.xpath("//a[@href]"):
            if self.in_header_footer_or_nav(anchor):
                continue

            href = anchor.get("href")
            if not href:
                continue

            parsed = urlparse(href)
            if parsed.scheme not in {"http", "https"}:
                continue

            if domain is not None and not self.host_matches(parsed.netloc, domain):
                continue

            urls.add(href)
        return urls

    def verify_url(self, url: str, *, redirects_remaining: int = 5) -> str | None:
        """Verify URL.

        A request failure or an exhausted redirect chain leaves the URL in place. Those
        outcomes do not show that the URL is invalid.

        Args:
            url (str): URL to verify.
            redirects_remaining (int): Redirects still allowed for this chain.

        Returns:
            str | None: The verified URL, the original URL when it could not be checked,
            or None when the URL is invalid.

        """
        location = urlparse(url).netloc.lower()
        if not location:
            return None
        if location.endswith(("linkedin.com", "slack.com", "youtube.com")):
            return url

        try:
            response = self.session.get(url, allow_redirects=False, timeout=TIMEOUT)
        except requests.exceptions.RequestException:
            logger.exception("Request failed", extra={"url": url})
            return url

        redirect_codes = {
            HTTPStatus.MOVED_PERMANENTLY,
            HTTPStatus.FOUND,
            HTTPStatus.SEE_OTHER,
            HTTPStatus.TEMPORARY_REDIRECT,
            HTTPStatus.PERMANENT_REDIRECT,
        }
        target = response.headers.get("Location") if response.status_code in redirect_codes else ""
        redirect_finished = response.status_code in redirect_codes and (
            redirects_remaining <= 0 or not target
        )
        if response.status_code == HTTPStatus.OK or redirect_finished:
            if response.status_code in redirect_codes and redirects_remaining <= 0:
                logger.warning("Stopped following redirects for %s", url)
            return url
        if target:
            return self.verify_url(
                urljoin(url, target),
                redirects_remaining=redirects_remaining - 1,
            )

        logger.warning("Couldn't verify URL %s", url)
        return None
