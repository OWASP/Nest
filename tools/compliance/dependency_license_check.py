"""Third-party dependency license compliance check."""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import http.client
import io
import json
import logging
import platform
import re
import shlex
import subprocess
import sys
import tarfile
import threading
import time
import tomllib
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote, urlsplit

import yaml

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = logging.getLogger(__name__)

ALLOWLIST_NAME = ".license-allowlist.json"
DEFAULT_MAX_WORKERS = 32
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_INLINE_LICENSE_LENGTH = 80
MAX_SPDX_NESTING_DEPTH = 64
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429
HTTP_NOT_FOUND = 404
RETRYABLE_HTTP_STATUSES = frozenset({HTTP_TOO_MANY_REQUESTS, 500, 502, 503, 504})
MAX_HTTP_ATTEMPTS = 3
HTTP_RETRY_BACKOFF_SECONDS = 0.5
MAX_RETRY_AFTER_SECONDS = 5.0
MAX_JSON_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_APKINDEX_RESPONSE_BYTES = 32 * 1024 * 1024
MAX_APKINDEX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024
MIN_PNPM_LOCKFILE_MAJOR = 6
MAX_PNPM_LOCKFILE_MAJOR = 9
APKINDEX_ENTRY_FIELD_COUNT = 2
FETCH_FAILED = "FETCH_FAILED"
SUPPORTED_ECOSYSTEMS = frozenset({"apk", "npm", "pypi"})
AMBIGUOUS_INLINE_LICENSES = frozenset(
    {"UNKNOWN", "OTHER", "DUAL LICENSE", "DUAL-LICENSE", "OTHER/PROPRIETARY LICENSE"}
)
RESERVED_UNALLOWABLE_LICENSES = AMBIGUOUS_INLINE_LICENSES | frozenset(
    {FETCH_FAILED, "NOASSERTION", "NONE"}
)
ALPINE_ARCH_ALIASES: dict[str, str] = {
    "386": "x86",
    "aarch64": "aarch64",
    "amd64": "x86_64",
    "arm": "armv7",
    "arm/v6": "armhf",
    "arm/v7": "armv7",
    "arm64": "aarch64",
    "arm64/v8": "aarch64",
    "armhf": "armhf",
    "armv6l": "armhf",
    "armv7": "armv7",
    "armv7l": "armv7",
    "i386": "x86",
    "i686": "x86",
    "ppc64le": "ppc64le",
    "riscv64": "riscv64",
    "s390x": "s390x",
    "x86": "x86",
    "x86_64": "x86_64",
}
SUPPORTED_APK_ARCHES = frozenset(ALPINE_ARCH_ALIASES.values())

PYPI_URL_TEMPLATE = "https://pypi.org/pypi/{name}/{version}/json"
NPM_URL_TEMPLATE = "https://registry.npmjs.org/{name}/{version}"
ALPINE_APKINDEX_URL_TEMPLATE = (
    "https://dl-cdn.alpinelinux.org/alpine/v{version}/{repo}/{arch}/APKINDEX.tar.gz"
)
ALPINE_REPOS = ("main", "community")
APK_VALUE_OPTIONS = frozenset(
    {
        "--arch",
        "--cache-dir",
        "--cache-max-age",
        "--keys-dir",
        "--progress-fd",
        "--root",
        "--virtual",
        "--wait",
        "-p",
        "-t",
    }
)
APK_BINARY = "apk"
APK_SBIN_BINARY = "/sbin/apk"
APK_BINARIES = frozenset({APK_BINARY, APK_SBIN_BINARY})
APK_REPO_OPTIONS = frozenset({"--repository", "--repositories-file", "-X"})
MALFORMED_SHELL_QUOTING_ERROR = "Malformed shell quoting"
APK_VERSION_SUFFIX_RANKS: dict[str, int] = {
    "alpha": -4,
    "beta": -3,
    "pre": -2,
    "rc": -1,
    "cvs": 1,
    "svn": 2,
    "git": 3,
    "hg": 4,
    "p": 5,
}
USER_AGENT = "owasp-nest-dependency-license-check/1.0"
_THREAD_LOCAL = threading.local()
_ALL_CONNECTIONS_LOCK = threading.Lock()
_ALL_CONNECTION_DICTS: dict[int, dict[str, http.client.HTTPSConnection]] = {}
_APK_INDEX_CACHE: dict[tuple[str, str], dict[str, tuple[str, str]]] = {}
_APK_INDEX_LOCK = threading.Lock()
_APK_INDEX_VERSION_LOCKS: dict[tuple[str, str], threading.Lock] = {}

CLASSIFIER_TO_SPDX: dict[str, str] = {
    "License :: OSI Approved :: GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)": (
        "GPL-2.0-or-later"
    ),
    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)": (
        "GPL-3.0-or-later"
    ),
    "License :: OSI Approved :: GNU Lesser General Public License v2 (LGPLv2)": "LGPL-2.1-only",
    "License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)": (
        "LGPL-2.1-or-later"
    ),
    "License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Mozilla Public License 1.1 (MPL 1.1)": "MPL-1.1",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}

REQUIREMENT_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*==\s*([^\s;#\\]+)")
SPDX_TOKEN_RE = re.compile(r"\(|\)|[^\s()]+")
SPDX_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-+ ]*$")
APK_WORD_RE = re.compile(r"\bapk\b")
ENV_ASSIGNMENT_RE = re.compile(r"^[A-Za-z_]\w*=", re.ASCII)
SHELL_CONTROL_PREFIXES = frozenset(
    {
        "!",
        "(",
        "command",
        "coproc",
        "do",
        "elif",
        "else",
        "exec",
        "for",
        "if",
        "nice",
        "nohup",
        "sudo",
        "then",
        "time",
        "until",
        "while",
        "{",
    }
)
SHELL_BINARIES = frozenset({"ash", "bash", "dash", "ksh", "sh", "zsh"})
SUPPORTED_REQUIREMENT_OPTIONS = frozenset(
    {
        "--no-binary",
        "--no-deps",
        "--only-binary",
        "--pre",
        "--prefer-binary",
        "--require-hashes",
    }
)


class DependencyLicenseCheckError(Exception):
    """Dependency license check failure."""

    def __init__(self, message: str, *, exit_code: int = 1) -> None:
        """Initialize the dependency license check error.

        Args:
            message (str): Error description.
            exit_code (int, optional): Process exit code to return. Defaults to 1.

        """
        super().__init__(message)
        self.exit_code = exit_code


def _canonical_package_key(ecosystem: str, name: str) -> str:
    """Return a canonical ecosystem-qualified package key (PEP 503 for PyPI)."""
    normalized = name.lower()
    if ecosystem == "pypi":
        normalized = re.sub(r"[-_.]+", "-", normalized)
    return f"{ecosystem}:{normalized}"


@dataclass(frozen=True)
class PackageRef:
    """Reference to a resolved third-party package."""

    ecosystem: str
    name: str
    version: str
    source: str

    @property
    def key(self) -> str:
        """Return the canonical ecosystem-qualified package key."""
        return _canonical_package_key(self.ecosystem, self.name)


@dataclass(frozen=True)
class LicenseViolation:
    """Disallowed or unresolvable package license finding."""

    package: PackageRef
    license_expr: str
    reason: str
    sources: tuple[str, ...] = ()


def _validate_exception_entry(
    raw_key: object,
    entry: object,
    path: Path,
) -> tuple[str, dict[str, str]]:
    """Validate a single policy exception entry and return its canonical key."""
    if not isinstance(raw_key, str) or ":" not in raw_key:
        message = f"Policy {path} exception key must be '<ecosystem>:<name>': {raw_key}"
        raise DependencyLicenseCheckError(message)
    ecosystem_raw, pkg_name = raw_key.split(":", 1)
    ecosystem = ecosystem_raw.lower()
    if ecosystem not in SUPPORTED_ECOSYSTEMS:
        message = (
            f"Policy {path} exception '{raw_key}' uses unsupported ecosystem '{ecosystem_raw}'"
        )
        raise DependencyLicenseCheckError(message)
    if not pkg_name.strip() or pkg_name != pkg_name.strip():
        message = f"Policy {path} exception '{raw_key}' must specify a nonblank package name"
        raise DependencyLicenseCheckError(message)
    if not isinstance(entry, dict):
        message = f"Policy {path} exception '{raw_key}' must be an object"
        raise DependencyLicenseCheckError(message)
    lic = entry.get("license")
    if not isinstance(lic, str) or not lic.strip():
        message = f"Policy {path} exception '{raw_key}' must specify a 'license' string"
        raise DependencyLicenseCheckError(message)
    reason = entry.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        message = f"Policy {path} exception '{raw_key}' must specify a nonblank 'reason' string"
        raise DependencyLicenseCheckError(message)
    if "version" in entry:
        version = entry["version"]
        if not isinstance(version, str) or not version.strip():
            message = f"Policy {path} exception '{raw_key}' must specify a nonblank 'version'"
            raise DependencyLicenseCheckError(message)
    return _canonical_package_key(ecosystem, pkg_name), entry


def _parse_exceptions(raw_exceptions: object, path: Path) -> dict[str, dict[str, str]]:
    """Validate and normalize package-level policy exceptions."""
    if not isinstance(raw_exceptions, dict):
        message = f"Policy {path} 'exceptions' must be a mapping"
        raise DependencyLicenseCheckError(message)

    normalized_exceptions: dict[str, dict[str, str]] = {}
    for raw_key, entry in raw_exceptions.items():
        canonical_key, validated_entry = _validate_exception_entry(raw_key, entry, path)
        if canonical_key in normalized_exceptions:
            message = f"Policy {path} defines duplicate exception key '{canonical_key}'"
            raise DependencyLicenseCheckError(message)
        normalized_exceptions[canonical_key] = validated_entry
    return normalized_exceptions


def _parse_allowed_licenses(raw: dict[object, object], path: Path) -> frozenset[str]:
    """Validate and normalize the policy ``allowed_licenses`` allowlist."""
    allowed = raw.get("allowed_licenses")
    if not isinstance(allowed, list) or not all(
        isinstance(item, str) and item.strip() for item in allowed
    ):
        message = f"Policy {path} must define a nonblank string list 'allowed_licenses'"
        raise DependencyLicenseCheckError(message)

    normalized_allowed: list[str] = []
    for item in allowed:
        stripped = item.strip()
        if stripped.upper() in RESERVED_UNALLOWABLE_LICENSES:
            message = f"Policy {path} 'allowed_licenses' cannot include reserved value '{item}'"
            raise DependencyLicenseCheckError(message)
        normalized_allowed.append(stripped)
    return frozenset(normalized_allowed)


def _parse_aliases(raw: dict[object, object], path: Path) -> dict[str, str]:
    """Validate and normalize the policy ``aliases`` mapping."""
    aliases = raw.get("aliases", {})
    if not isinstance(aliases, dict) or not all(
        isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
        for k, v in aliases.items()
    ):
        message = f"Policy {path} 'aliases' must be a nonblank string mapping"
        raise DependencyLicenseCheckError(message)

    for alias_key, alias_value in aliases.items():
        if (
            alias_key.strip().upper() in RESERVED_UNALLOWABLE_LICENSES
            or alias_value.strip().upper() in RESERVED_UNALLOWABLE_LICENSES
        ):
            message = (
                f"Policy {path} 'aliases' cannot map reserved license "
                f"'{alias_key}' -> '{alias_value}'"
            )
            raise DependencyLicenseCheckError(message)
    return aliases


@dataclass(frozen=True)
class LicensePolicy:
    """Allowlist, alias normalization, and package exception policy."""

    allowed_licenses: frozenset[str]
    aliases: dict[str, str]
    exceptions: dict[str, dict[str, str]]

    @classmethod
    def from_file(cls, path: Path) -> LicensePolicy:
        """Load and validate policy configuration from a JSON file.

        Args:
            path (Path): Path to the JSON policy file.

        Returns:
            LicensePolicy: Parsed policy instance.

        Raises:
            DependencyLicenseCheckError: If the policy file is missing or invalid.

        """
        if not path.is_file():
            message = f"Missing license policy file: {path}"
            raise DependencyLicenseCheckError(message)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            message = f"Invalid license policy file {path}: {error}"
            raise DependencyLicenseCheckError(message) from error

        if not isinstance(raw, dict):
            message = f"Policy {path} must be a JSON object"
            raise DependencyLicenseCheckError(message)

        return cls(
            allowed_licenses=_parse_allowed_licenses(raw, path),
            aliases=_parse_aliases(raw, path),
            exceptions=_parse_exceptions(raw.get("exceptions", {}), path),
        )


MetadataFetcher = Callable[[str, str, str], str]


class _ResponseSizeError(Exception):
    """HTTP response exceeded the configured byte limit."""


def _get_https_connection(host: str) -> http.client.HTTPSConnection:
    """Return a thread-local keep-alive HTTPS connection for ``host``."""
    connections: dict[str, http.client.HTTPSConnection] | None = getattr(
        _THREAD_LOCAL, "connections", None
    )
    if connections is None:
        connections = {}
        _THREAD_LOCAL.connections = connections
    with _ALL_CONNECTIONS_LOCK:
        _ALL_CONNECTION_DICTS.setdefault(id(connections), connections)
    conn = connections.get(host)
    if conn is None:
        conn = http.client.HTTPSConnection(host, timeout=DEFAULT_TIMEOUT_SECONDS)
        connections[host] = conn
    return conn


def _discard_https_connection(
    host: str,
    conn: http.client.HTTPSConnection | None = None,
) -> None:
    """Close and remove a cached thread-local HTTPS connection for ``host``."""
    connections: dict[str, http.client.HTTPSConnection] | None = getattr(
        _THREAD_LOCAL, "connections", None
    )
    popped = connections.pop(host, None) if connections else None
    target = popped or conn
    if target is not None:
        close = getattr(target, "close", None)
        if callable(close):
            close()


def close_https_connections() -> None:
    """Close and unregister all cached keep-alive HTTPS connections across threads."""
    with _ALL_CONNECTIONS_LOCK:
        for connections in _ALL_CONNECTION_DICTS.values():
            for conn in connections.values():
                close = getattr(conn, "close", None)
                if callable(close):
                    close()
            connections.clear()
        _ALL_CONNECTION_DICTS.clear()


def _retry_delay_seconds(response: http.client.HTTPResponse, attempt: int) -> float:
    """Compute bounded retry delay from ``Retry-After`` or exponential backoff."""
    default_delay = HTTP_RETRY_BACKOFF_SECONDS * (2**attempt)
    getheader = getattr(response, "getheader", None)
    if not callable(getheader):
        return default_delay
    raw_retry_after = getheader("Retry-After")
    if not isinstance(raw_retry_after, str):
        return default_delay
    try:
        parsed_delay = float(raw_retry_after.strip())
    except ValueError:
        return default_delay
    return max(0.0, min(parsed_delay, MAX_RETRY_AFTER_SECONDS))


def _parse_content_length(response: http.client.HTTPResponse) -> int | None:
    """Return a validated integer ``Content-Length`` header if present."""
    getheader = getattr(response, "getheader", None)
    if not callable(getheader):
        return None
    raw_length = getheader("Content-Length")
    if not isinstance(raw_length, str):
        return None
    stripped = raw_length.strip()
    if stripped.isascii() and stripped.isdigit():
        return int(stripped)
    return None


def _read_response_bytes(
    response: http.client.HTTPResponse,
    max_bytes: int,
    url: str,
) -> bytes:
    """Read an HTTP response body while enforcing ``max_bytes`` and length checks."""
    expected_length = _parse_content_length(response)
    if expected_length is not None and expected_length > max_bytes:
        close_resp = getattr(response, "close", None)
        if callable(close_resp):
            close_resp()
        message = f"Response from {url} exceeded {max_bytes} bytes"
        raise _ResponseSizeError(message)
    body = response.read(max_bytes + 1)
    if len(body) > max_bytes:
        close_resp = getattr(response, "close", None)
        if callable(close_resp):
            close_resp()
        message = f"Response from {url} exceeded {max_bytes} bytes"
        raise _ResponseSizeError(message)
    if expected_length is not None and len(body) < expected_length:
        close_resp = getattr(response, "close", None)
        if callable(close_resp):
            close_resp()
        raise http.client.IncompleteRead(body, expected_length - len(body))
    return body


def _raise_http_status_error(
    status: int,
    url: str,
    status_error_template: str,
    not_found_template: str | None,
) -> None:
    """Raise a ``DependencyLicenseCheckError`` for a non-200 HTTP status."""
    if status == HTTP_NOT_FOUND and not_found_template is not None:
        message = not_found_template.format(url=url)
        raise DependencyLicenseCheckError(message)
    message = status_error_template.format(status=status, url=url)
    raise DependencyLicenseCheckError(message)


def _attempt_http_get(
    host: str,
    path: str,
    url: str,
    *,
    headers: dict[str, str],
    max_bytes: int,
    attempt: int,
    can_retry: bool,
) -> tuple[int, bytes, float | None]:
    """Execute one HTTPS GET attempt, returning ``(status, body, retry_delay)``."""
    conn: http.client.HTTPSConnection | None = None
    try:
        conn = _get_https_connection(host)
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if can_retry and response.status in RETRYABLE_HTTP_STATUSES:
            delay = _retry_delay_seconds(response, attempt)
            close_resp = getattr(response, "close", None)
            if callable(close_resp):
                close_resp()
            _discard_https_connection(host, conn)
            return response.status, b"", delay
        body = _read_response_bytes(response, max_bytes, url)
    except _ResponseSizeError as error:
        _discard_https_connection(host, conn)
        raise DependencyLicenseCheckError(str(error)) from error
    except (http.client.HTTPException, OSError, ValueError):
        _discard_https_connection(host, conn)
        raise
    return response.status, body, None


def _http_get_bytes(
    url: str,
    *,
    headers: dict[str, str],
    max_bytes: int,
    error_prefix: str,
    status_error_template: str,
    not_found_template: str | None = None,
) -> bytes:
    """Perform a bounded HTTPS GET request with retries for transient failures."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        message = f"Refusing non-HTTPS registry URL: {url}"
        raise DependencyLicenseCheckError(message)

    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    for attempt in range(MAX_HTTP_ATTEMPTS):
        can_retry = attempt + 1 < MAX_HTTP_ATTEMPTS
        try:
            status, body, retry_delay = _attempt_http_get(
                parsed.netloc,
                path,
                url,
                headers=headers,
                max_bytes=max_bytes,
                attempt=attempt,
                can_retry=can_retry,
            )
        except (http.client.HTTPException, OSError, ValueError) as error:
            if can_retry:
                time.sleep(HTTP_RETRY_BACKOFF_SECONDS * (2**attempt))
                continue
            message = f"{error_prefix} from {url}: {error}"
            raise DependencyLicenseCheckError(message) from error

        if retry_delay is not None:
            time.sleep(retry_delay)
            continue
        if status == HTTP_OK:
            return body
        _raise_http_status_error(status, url, status_error_template, not_found_template)

    message = f"{error_prefix} from {url}: exhausted retries"
    raise DependencyLicenseCheckError(message)


def default_fetch_json(url: str) -> dict[str, object]:
    """Fetch and decode JSON from an HTTPS registry endpoint.

    Args:
        url (str): HTTPS URL to request.

    Returns:
        dict[str, object]: Decoded JSON payload.

    Raises:
        DependencyLicenseCheckError: If the URL scheme is invalid or the request fails.

    """
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    body = _http_get_bytes(
        url,
        headers=headers,
        max_bytes=MAX_JSON_RESPONSE_BYTES,
        error_prefix="Failed to fetch registry metadata",
        status_error_template="Registry HTTP error {status} for {url}",
        not_found_template="Registry metadata not found (404): {url}",
    )
    try:
        decoded = json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
        message = f"Failed to fetch registry metadata from {url}: {error}"
        raise DependencyLicenseCheckError(message) from error

    if not isinstance(decoded, dict):
        message = f"Registry metadata from {url} must be a JSON object"
        raise DependencyLicenseCheckError(message)
    return decoded


def _extract_classifier_licenses(info: dict[str, object]) -> list[str]:
    """Extract unique mapped SPDX identifiers from PyPI classifiers."""
    classifiers = info.get("classifiers")
    if not isinstance(classifiers, list):
        return []
    mapped_licenses: list[str] = []
    for classifier in classifiers:
        if not isinstance(classifier, str) or not classifier.startswith("License ::"):
            continue
        mapped = CLASSIFIER_TO_SPDX.get(classifier, "UNKNOWN")
        if mapped not in mapped_licenses:
            mapped_licenses.append(mapped)
    return mapped_licenses


def _extract_inline_license(info: dict[str, object]) -> str | None:
    """Return a concise inline ``info.license`` value when unambiguous."""
    raw_license = info.get("license")
    if not isinstance(raw_license, str):
        return None
    cleaned = raw_license.strip()
    is_valid = (
        bool(cleaned)
        and cleaned.upper() not in AMBIGUOUS_INLINE_LICENSES
        and "\n" not in cleaned
        and len(cleaned) <= MAX_INLINE_LICENSE_LENGTH
    )
    return cleaned if is_valid else None


def extract_pypi_license(payload: dict[str, object]) -> str:
    """Extract the most specific license expression from PyPI JSON metadata.

    Args:
        payload (dict[str, object]): Decoded PyPI package JSON response.

    Returns:
        str: License expression or ``UNKNOWN`` if none is declared.

    """
    info = payload.get("info")
    if not isinstance(info, dict):
        return "UNKNOWN"

    license_expr = info.get("license_expression")
    if isinstance(license_expr, str) and license_expr.strip():
        return license_expr.strip()

    inline = _extract_inline_license(info)
    if inline is not None:
        return inline

    classifier_licenses = _extract_classifier_licenses(info)
    if len(classifier_licenses) == 1:
        return classifier_licenses[0]
    if classifier_licenses:
        return " AND ".join(classifier_licenses)
    return "UNKNOWN"


def extract_npm_license(payload: dict[str, object]) -> str:
    """Extract the license expression from npm registry version metadata.

    Args:
        payload (dict[str, object]): Decoded npm version JSON response.

    Returns:
        str: License expression or ``UNKNOWN`` if none is declared.

    """
    lic = payload.get("license")
    if isinstance(lic, str) and lic.strip():
        return lic.strip()
    if isinstance(lic, dict):
        lic_type = lic.get("type")
        if isinstance(lic_type, str) and lic_type.strip():
            return lic_type.strip()
    licenses = payload.get("licenses")
    if isinstance(licenses, list):
        names = [
            item["type"].strip()
            for item in licenses
            if isinstance(item, dict) and isinstance(item.get("type"), str)
        ]
        if names:
            return " OR ".join(names)
    return "UNKNOWN"


def _default_apk_arch() -> str:
    """Return the Alpine package architecture matching the host platform."""
    machine = platform.machine().lower()
    arch = ALPINE_ARCH_ALIASES.get(machine)
    if arch is None:
        message = f"Unsupported host architecture for Alpine APKINDEX: '{machine}'"
        raise DependencyLicenseCheckError(message)
    return arch


def _arch_from_platform_flag(from_line: str, relative: str) -> str | None:
    """Extract an Alpine architecture from a ``FROM --platform=...`` flag if present."""
    match = re.search(r"--platform=(\S+)", from_line, re.IGNORECASE)
    if not match:
        return None
    target = match.group(1).strip().strip("\"'").lower()
    platform_key = target.removeprefix("linux/")
    arch = ALPINE_ARCH_ALIASES.get(platform_key)
    if arch is None:
        message = f"Unsupported Dockerfile --platform '{target}' in {relative}"
        raise DependencyLicenseCheckError(message)
    return arch


def _fetch_apk_index_text(url: str) -> str:
    """Fetch and extract the ``APKINDEX`` text from an Alpine repository archive."""
    body = _http_get_bytes(
        url,
        headers={"User-Agent": USER_AGENT},
        max_bytes=MAX_APKINDEX_RESPONSE_BYTES,
        error_prefix="Failed to fetch Alpine APKINDEX",
        status_error_template="Alpine APKINDEX HTTP error {status} for {url}",
    )
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(body), mode="rb") as gz_stream:
            tar_bytes = gz_stream.read(MAX_APKINDEX_UNCOMPRESSED_BYTES + 1)
        if len(tar_bytes) > MAX_APKINDEX_UNCOMPRESSED_BYTES:
            message = (
                f"Uncompressed Alpine APKINDEX from {url} exceeded "
                f"{MAX_APKINDEX_UNCOMPRESSED_BYTES} bytes"
            )
            raise DependencyLicenseCheckError(message)
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as archive:
            try:
                member = archive.extractfile("APKINDEX")
            except KeyError as error:
                message = f"Missing APKINDEX entry in {url}"
                raise DependencyLicenseCheckError(message) from error
            if member is None:
                message = f"Missing APKINDEX entry in {url}"
                raise DependencyLicenseCheckError(message)
            index_bytes = member.read(MAX_APKINDEX_UNCOMPRESSED_BYTES + 1)
    except (tarfile.TarError, EOFError, zlib.error, OSError) as error:
        message = f"Failed to fetch Alpine APKINDEX from {url}: {error}"
        raise DependencyLicenseCheckError(message) from error
    if len(index_bytes) > MAX_APKINDEX_UNCOMPRESSED_BYTES:
        message = (
            f"Uncompressed Alpine APKINDEX from {url} exceeded "
            f"{MAX_APKINDEX_UNCOMPRESSED_BYTES} bytes"
        )
        raise DependencyLicenseCheckError(message)
    return index_bytes.decode("utf-8", errors="replace")


def _parse_apk_index_text(
    index_text: str,
) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    """Parse ``APKINDEX`` text into package and virtual-provide ``(version, license)`` maps."""
    packages: dict[str, tuple[str, str]] = {}
    provides: dict[str, tuple[str, str]] = {}
    for block in index_text.strip().split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key] = value
        pkg_name = fields.get("P")
        pkg_version = fields.get("V", "")
        pkg_license = fields.get("L")
        if not pkg_name or not pkg_license:
            continue
        packages.setdefault(pkg_name, (pkg_version, pkg_license))
        for prov in fields.get("p", "").split():
            prov_name, _, prov_ver = prov.partition("=")
            if prov_name:
                provides.setdefault(prov_name, (prov_ver or pkg_version, pkg_license))
    return packages, provides


@dataclass(frozen=True)
class _ApkVersion:
    """Parsed Alpine package version components for ``apk`` ordering."""

    nums: tuple[str, ...]
    letter: str
    suffixes: tuple[tuple[int, str], ...]
    extra: str
    rev: str


def _normalize_decimal_str(raw: str) -> str:
    """Normalize a non-negative decimal digit string without integer conversion."""
    return raw.lstrip("0") or "0"


def _compare_decimal_strings(lhs: str, rhs: str) -> int:
    """Compare normalized non-negative decimal digit strings numerically."""
    lhs_key = (len(lhs), lhs)
    rhs_key = (len(rhs), rhs)
    return (lhs_key > rhs_key) - (lhs_key < rhs_key)


def _parse_apk_version(raw: str) -> _ApkVersion:
    """Parse an Alpine package version string according to ``apk`` ordering rules."""
    base, rev_sep, rev_part = raw.rpartition("-r")
    if rev_sep and rev_part.isdigit():
        rev = _normalize_decimal_str(rev_part)
    else:
        base = raw
        rev = "0"
    match = re.match(
        r"^(\d+(?:\.\d+)*)([a-z])?"
        r"((?:_(?:alpha|beta|pre|rc|cvs|svn|git|hg|p)\d*)*)(.*)$",
        base,
        re.ASCII,
    )
    if not match:
        return _ApkVersion(nums=(), letter="", suffixes=(), extra=base, rev=rev)
    nums = tuple(match.group(1).split("."))
    letter = match.group(2) or ""
    raw_suffixes = match.group(3)
    suffixes = tuple(
        (APK_VERSION_SUFFIX_RANKS[tag], _normalize_decimal_str(num) if num else "0")
        for tag, num in re.findall(
            r"_(alpha|beta|pre|rc|cvs|svn|git|hg|p)(\d*)",
            raw_suffixes,
            re.ASCII,
        )
    )
    return _ApkVersion(
        nums=nums,
        letter=letter,
        suffixes=suffixes,
        extra=match.group(4),
        rev=rev,
    )


def _compare_apk_num_part(lhs_part: str, rhs_part: str, *, is_first: bool = False) -> int:
    """Compare a single dotted APK numeric token."""
    if is_first:
        return _compare_decimal_strings(
            _normalize_decimal_str(lhs_part), _normalize_decimal_str(rhs_part)
        )
    if lhs_part.startswith("0") or rhs_part.startswith("0"):
        return (lhs_part > rhs_part) - (lhs_part < rhs_part)
    return _compare_decimal_strings(lhs_part, rhs_part)


def _compare_apk_nums(lhs_nums: tuple[str, ...], rhs_nums: tuple[str, ...]) -> int:
    """Compare dotted APK numeric tokens preserving leading-zero fractional order."""
    for index, (lhs_part, rhs_part) in enumerate(zip(lhs_nums, rhs_nums, strict=False)):
        part_cmp = _compare_apk_num_part(lhs_part, rhs_part, is_first=(index == 0))
        if part_cmp:
            return part_cmp
    return (len(lhs_nums) > len(rhs_nums)) - (len(lhs_nums) < len(rhs_nums))


def _compare_apk_suffixes(
    lhs_suffixes: tuple[tuple[int, str], ...],
    rhs_suffixes: tuple[tuple[int, str], ...],
) -> int:
    """Compare Alpine version suffix sequences with ``(0, "0")`` padding."""
    max_suffixes = max(len(lhs_suffixes), len(rhs_suffixes))
    for index in range(max_suffixes):
        lhs_rank, lhs_num = lhs_suffixes[index] if index < len(lhs_suffixes) else (0, "0")
        rhs_rank, rhs_num = rhs_suffixes[index] if index < len(rhs_suffixes) else (0, "0")
        if lhs_rank != rhs_rank:
            return (lhs_rank > rhs_rank) - (lhs_rank < rhs_rank)
        num_cmp = _compare_decimal_strings(lhs_num, rhs_num)
        if num_cmp:
            return num_cmp
    return 0


def _compare_apk_versions(lhs_raw: str, rhs_raw: str) -> int:
    """Compare two Alpine version strings using ``apk`` ordering semantics."""
    lhs = _parse_apk_version(lhs_raw)
    rhs = _parse_apk_version(rhs_raw)
    return (
        _compare_apk_nums(lhs.nums, rhs.nums)
        or (lhs.letter > rhs.letter) - (lhs.letter < rhs.letter)
        or _compare_apk_suffixes(lhs.suffixes, rhs.suffixes)
        or (lhs.extra > rhs.extra) - (lhs.extra < rhs.extra)
        or _compare_decimal_strings(lhs.rev, rhs.rev)
    )


def _normalize_apk_nums_for_prefix(nums: tuple[str, ...]) -> tuple[str, ...]:
    """Normalize only the first APK version component for prefix matching."""
    if not nums:
        return ()
    return (_normalize_decimal_str(nums[0]), *nums[1:])


def _apk_prefix_match(installed_ver: str, target: str) -> bool:
    """Return whether ``installed_ver`` matches Alpine ``~`` prefix ``target``."""
    if installed_ver == target:
        return True
    lhs = _parse_apk_version(installed_ver)
    rhs = _parse_apk_version(target)
    if not rhs.nums or rhs.extra:
        return False
    lhs_nums = _normalize_apk_nums_for_prefix(lhs.nums)
    rhs_nums = _normalize_apk_nums_for_prefix(rhs.nums)
    if re.search(r"-r\d+$", target, re.ASCII):
        return (
            lhs_nums == rhs_nums
            and lhs.letter == rhs.letter
            and (lhs.suffixes == rhs.suffixes and lhs.extra == rhs.extra and lhs.rev == rhs.rev)
        )
    if rhs.suffixes:
        return (
            lhs_nums == rhs_nums
            and lhs.letter == rhs.letter
            and lhs.suffixes[: len(rhs.suffixes)] == rhs.suffixes
        )
    if rhs.letter:
        return lhs_nums == rhs_nums and lhs.letter == rhs.letter
    return lhs_nums[: len(rhs_nums)] == rhs_nums


def _apk_version_satisfies(installed_ver: str, constraint: str) -> bool:
    """Return whether ``installed_ver`` satisfies an Alpine ``apk`` version constraint."""
    op_match = re.match(r"^(>=|<=|==|=~|>~|<~|[=<>~])(.+)$", constraint)
    if not op_match or not installed_ver:
        return False
    op, target = op_match.group(1), op_match.group(2)
    if not _parse_apk_version(installed_ver).nums or not _parse_apk_version(target).nums:
        return False
    if op in {"=", "=="}:
        return installed_ver == target
    if op in {"~", "=~"}:
        return _apk_prefix_match(installed_ver, target)
    cmp_result = _compare_apk_versions(installed_ver, target)
    comparisons = {
        ">~": _apk_prefix_match(installed_ver, target) or cmp_result > 0,
        "<~": _apk_prefix_match(installed_ver, target) or cmp_result < 0,
        ">=": cmp_result >= 0,
        "<=": cmp_result <= 0,
        ">": cmp_result > 0,
        "<": cmp_result < 0,
    }
    return comparisons[op]


def _lookup_apk_cache(
    cache_key: tuple[str, str],
    scan_failures: dict[tuple[str, str], str] | None,
) -> dict[str, tuple[str, str]] | None:
    """Return a cached ``APKINDEX`` or raise any recorded scan failure for ``cache_key``."""
    cached = _APK_INDEX_CACHE.get(cache_key)
    if cached is not None:
        return cached
    if scan_failures is not None and cache_key in scan_failures:
        raise DependencyLicenseCheckError(scan_failures[cache_key])
    return None


def _fetch_merged_apk_index(alpine_version: str, resolved_arch: str) -> dict[str, tuple[str, str]]:
    """Fetch and merge ``main`` and ``community`` Alpine ``APKINDEX`` entries."""
    licenses: dict[str, tuple[str, str]] = {}
    provides_licenses: dict[str, tuple[str, str]] = {}
    for repo in ALPINE_REPOS:
        url = ALPINE_APKINDEX_URL_TEMPLATE.format(
            version=quote(alpine_version, safe="."),
            repo=repo,
            arch=quote(resolved_arch, safe=""),
        )
        pkgs, provs = _parse_apk_index_text(_fetch_apk_index_text(url))
        for k, v in pkgs.items():
            licenses.setdefault(k, v)
        for k, v in provs.items():
            provides_licenses.setdefault(k, v)
    return {**provides_licenses, **licenses}


def default_fetch_apk_index(
    alpine_version: str,
    arch: str | None = None,
) -> dict[str, tuple[str, str]]:
    """Fetch and index Alpine ``APKINDEX`` package versions and licenses.

    Args:
        alpine_version (str): Alpine major.minor version (for example ``3.23``).
        arch (str, optional): Target Alpine architecture (for example ``aarch64`` or
            ``x86_64``). Defaults to ``None`` (auto-detected host architecture).

    Returns:
        dict[str, tuple[str, str]]: Mapping from package or provide name to
            ``(version, license)``.

    Raises:
        DependencyLicenseCheckError: If fetching or parsing ``APKINDEX`` fails.

    """
    resolved_arch = arch or _default_apk_arch()
    cache_key = (alpine_version, resolved_arch)
    scan_failures: dict[tuple[str, str], str] | None = getattr(
        _THREAD_LOCAL, "apk_scan_failures", None
    )
    with _APK_INDEX_LOCK:
        if (cached := _lookup_apk_cache(cache_key, scan_failures)) is not None:
            return cached
        version_lock = _APK_INDEX_VERSION_LOCKS.setdefault(cache_key, threading.Lock())

    with version_lock:
        with _APK_INDEX_LOCK:
            if (cached := _lookup_apk_cache(cache_key, scan_failures)) is not None:
                return cached
        try:
            merged = _fetch_merged_apk_index(alpine_version, resolved_arch)
        except DependencyLicenseCheckError as error:
            if scan_failures is not None:
                with _APK_INDEX_LOCK:
                    scan_failures[cache_key] = str(error)
            raise

        with _APK_INDEX_LOCK:
            _APK_INDEX_CACHE[cache_key] = merged
        return merged


def _resolve_apk_index(
    alpine_version: str,
    arch: str | None,
    index_fetcher: (
        Callable[[str, str], dict[str, tuple[str, str] | str]]
        | Callable[[str], dict[str, tuple[str, str] | str]]
    ),
) -> dict[str, tuple[str, str] | str]:
    """Fetch an Alpine ``APKINDEX`` mapping for ``alpine_version`` and optional ``arch``."""
    if not arch:
        return index_fetcher(alpine_version)  # type: ignore[call-arg]
    try:
        return index_fetcher(alpine_version, arch)  # type: ignore[call-arg]
    except TypeError:
        return index_fetcher(alpine_version)  # type: ignore[call-arg]


def fetch_apk_license(
    name: str,
    version: str,
    *,
    index_fetcher: (
        Callable[[str, str], dict[str, tuple[str, str] | str]]
        | Callable[[str], dict[str, tuple[str, str] | str]]
    ) = default_fetch_apk_index,
) -> str:
    """Resolve the license expression for an Alpine ``apk`` package.

    Args:
        name (str): Alpine package or virtual provide name.
        version (str): Alpine ``major.minor``, ``major.minor:arch``, or
            ``major.minor:arch:constraint``.
        index_fetcher (Callable[..., dict[str, tuple[str, str] | str]], optional):
            APKINDEX fetch helper. Defaults to ``default_fetch_apk_index``.

    Returns:
        str: License expression or ``UNKNOWN`` if not found.

    Raises:
        DependencyLicenseCheckError: If a pinned/constrained version cannot be verified.

    """
    alpine_version, _, remainder = version.partition(":")
    raw_arch, _, constraint = remainder.partition(":")
    index = _resolve_apk_index(alpine_version, raw_arch or None, index_fetcher)

    entry = index.get(name)
    if entry is None:
        return "UNKNOWN"
    if isinstance(entry, tuple) and len(entry) == APKINDEX_ENTRY_FIELD_COUNT:
        index_ver, lic = entry
        if not isinstance(index_ver, str) or not isinstance(lic, str):
            message = f"Malformed Alpine APKINDEX entry for '{name}' in v{alpine_version}"
            raise DependencyLicenseCheckError(message)
        if constraint and not _apk_version_satisfies(index_ver, constraint):
            message = (
                f"Alpine APKINDEX version '{index_ver}' does not satisfy "
                f"'{name}{constraint}' for v{alpine_version}"
            )
            raise DependencyLicenseCheckError(message)
        return lic
    if not isinstance(entry, str):
        message = f"Malformed Alpine APKINDEX entry for '{name}' in v{alpine_version}"
        raise DependencyLicenseCheckError(message)
    if constraint:
        message = f"Cannot verify Alpine version constraint '{name}{constraint}'"
        raise DependencyLicenseCheckError(message)
    return entry


def fetch_package_license(
    ecosystem: str,
    name: str,
    version: str,
    *,
    json_fetcher: Callable[[str], dict[str, object]] = default_fetch_json,
) -> str:
    """Resolve the declared license expression for a package from its registry.

    Args:
        ecosystem (str): Package ecosystem (``pypi``, ``npm``, or ``apk``).
        name (str): Package name.
        version (str): Exact pinned package version (or Alpine ``major.minor`` for ``apk``).
        json_fetcher (Callable[[str], dict[str, object]], optional): JSON fetch helper.
            Defaults to ``default_fetch_json``.

    Returns:
        str: Extracted license expression.

    Raises:
        DependencyLicenseCheckError: If the ecosystem is unsupported or fetch fails.

    """
    if ecosystem == "pypi":
        url = PYPI_URL_TEMPLATE.format(name=quote(name, safe=""), version=quote(version, safe=""))
        return extract_pypi_license(json_fetcher(url))
    if ecosystem == "npm":
        encoded_name = quote(name, safe="@")
        url = NPM_URL_TEMPLATE.format(name=encoded_name, version=quote(version, safe=""))
        return extract_npm_license(json_fetcher(url))
    if ecosystem == "apk":
        return fetch_apk_license(name, version)
    message = f"Unsupported package ecosystem: {ecosystem}"
    raise DependencyLicenseCheckError(message)


def _parse_poetry_package(pkg: dict[object, object], relative: str) -> PackageRef:
    """Validate and convert a single ``poetry.lock`` package entry."""
    pkg_name = pkg.get("name")
    pkg_version = pkg.get("version")
    if (
        not isinstance(pkg_name, str)
        or not pkg_name.strip()
        or not isinstance(pkg_version, str)
        or not pkg_version.strip()
    ):
        message = f"Invalid Poetry package entry in {relative}"
        raise DependencyLicenseCheckError(message)
    pkg_source = pkg.get("source")
    if pkg_source is not None:
        source_type = pkg_source.get("type") if isinstance(pkg_source, dict) else None
        if source_type != "pypi":
            message = f"Unsupported Poetry source '{source_type}' for {pkg_name} in {relative}"
            raise DependencyLicenseCheckError(message)
    return PackageRef(
        ecosystem="pypi",
        name=pkg_name,
        version=pkg_version,
        source=relative,
    )


def parse_poetry_lock(path: Path, root: Path) -> list[PackageRef]:
    """Parse pinned packages from a ``poetry.lock`` file.

    Args:
        path (Path): Absolute path to ``poetry.lock``.
        root (Path): Repository root for relative source reporting.

    Returns:
        list[PackageRef]: Parsed PyPI package references.

    Raises:
        DependencyLicenseCheckError: If the TOML file cannot be parsed or uses an
            unsupported package source.

    """
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    relative = path.relative_to(root).as_posix()
    raw_packages = data.get("package", [])
    if not isinstance(raw_packages, list) or not all(
        isinstance(pkg, dict) and "name" in pkg and "version" in pkg for pkg in raw_packages
    ):
        message = f"Invalid Poetry package table in {relative}"
        raise DependencyLicenseCheckError(message)

    return [_parse_poetry_package(pkg, relative) for pkg in raw_packages]


def _join_requirement_lines(raw_lines: Sequence[str]) -> list[str]:
    """Join backslash-continued requirement lines while stripping blank and comment lines."""
    joined_lines: list[str] = []
    buffer = ""
    continuing = False
    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            if continuing:
                joined_lines.append(buffer)
                buffer = ""
                continuing = False
            continue
        rstripped = line.rstrip()
        content = rstripped if continuing else stripped
        if rstripped.endswith("\\"):
            buffer += content[:-1]
            continuing = True
            continue
        joined_lines.append(buffer + content)
        buffer = ""
        continuing = False
    if continuing:
        joined_lines.append(buffer)
    return joined_lines


def _extract_requirement_include_target(entry: str) -> str | None:
    """Return the included file target for ``-r`` / ``--requirement`` directives."""
    if not entry.startswith(("-r", "--requirement")):
        return None
    cleaned = re.sub(r"(?:^|\s)#.*$", "", entry).strip()
    try:
        tokens = shlex.split(cleaned)
    except ValueError:
        return None
    if not tokens:
        return None
    first = tokens[0]
    target: str | None = None
    if first in {"-r", "--requirement"}:
        target = tokens[1] if len(tokens) > 1 else None
    elif first.startswith("--requirement="):
        target = first.removeprefix("--requirement=") or None
    elif first.startswith("-r"):
        target = first.removeprefix("-r") or None
    return target


def _resolve_requirement_include(
    entry: str,
    containing_file: Path,
    root: Path,
) -> Path | None:
    """Resolve an included requirements file path relative to ``containing_file``."""
    parts = entry.split(None, 1)
    if not parts:
        return None
    first_tok = parts[0].split("=", 1)[0]
    if first_tok != "--requirement" and not first_tok.startswith("-r"):
        return None
    target = _extract_requirement_include_target(entry)
    if target is None:
        message = f"Malformed requirements include directive '{entry}' in {containing_file}"
        raise DependencyLicenseCheckError(message)
    resolved_root = root.resolve()
    try:
        include_path = (containing_file.parent / target).resolve()
    except (OSError, ValueError) as error:
        message = f"Invalid included requirements file '{target}' in {containing_file}"
        raise DependencyLicenseCheckError(message) from error
    if not include_path.is_relative_to(resolved_root) or not include_path.is_file():
        message = f"Invalid included requirements file '{target}' in {containing_file}"
        raise DependencyLicenseCheckError(message)
    return include_path


def parse_requirements_txt(
    path: Path,
    root: Path,
    *,
    _visited: set[Path] | None = None,
) -> list[PackageRef]:
    """Parse pinned ``name==version`` entries from a ``requirements*.txt`` file.

    Args:
        path (Path): Absolute path to the requirements file.
        root (Path): Repository root for relative source reporting.
        _visited (set[Path], optional): Already-visited resolved requirement file
            paths used to prevent include cycles. Defaults to ``None``.

    Returns:
        list[PackageRef]: Parsed PyPI package references.

    Raises:
        DependencyLicenseCheckError: If an included requirements file is missing or
            invalid, or if the file contains unsupported source options or entries.

    """
    visited = _visited if _visited is not None else set()
    resolved_path = path.resolve()
    if resolved_path in visited:
        return []
    visited.add(resolved_path)

    relative = resolved_path.relative_to(root.resolve()).as_posix()
    try:
        raw_text = resolved_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        message = f"Failed to read {relative}: {error}"
        raise DependencyLicenseCheckError(message) from error
    joined_lines = _join_requirement_lines(raw_text.splitlines())

    refs: list[PackageRef] = []
    for entry in joined_lines:
        include_path = _resolve_requirement_include(entry, resolved_path, root)
        if include_path is not None:
            refs.extend(parse_requirements_txt(include_path, root, _visited=visited))
            continue
        if entry.startswith(("-", "--")):
            opt = entry.split("=", 1)[0].split(None, 1)[0]
            if opt not in SUPPORTED_REQUIREMENT_OPTIONS:
                message = f"Unsupported requirements source option '{opt}' in {relative}"
                raise DependencyLicenseCheckError(message)
            continue
        match = REQUIREMENT_LINE_RE.match(entry)
        if match:
            refs.append(
                PackageRef(
                    ecosystem="pypi",
                    name=match.group(1),
                    version=match.group(2),
                    source=relative,
                )
            )
        else:
            sanitized = re.sub(r"[\x00-\x1f\x7f]+", " ", entry)
            message = f"Unsupported requirement entry in {relative}: {sanitized}"
            raise DependencyLicenseCheckError(message)
    return refs


def _split_pnpm_package_key(raw_key: str) -> tuple[str, str] | None:
    """Split a pnpm lockfile package key into ``(name, version)``."""
    key = raw_key.lstrip("/")
    if "(" in key:
        key = key.split("(", 1)[0]
    name, sep, version = key.rpartition("@")
    if not sep or not name or not version:
        return None
    return name, version


def _parse_pnpm_package_entry(
    key: object,
    entry: object,
    path: Path,
    relative: str,
) -> tuple[str, str]:
    """Validate a single ``pnpm-lock.yaml`` package entry and return ``(name, version)``."""
    if not isinstance(key, str):
        message = f"Invalid pnpm lockfile {path}: non-string package key"
        raise DependencyLicenseCheckError(message)
    parsed = _split_pnpm_package_key(key)
    if parsed is None:
        message = f"Invalid pnpm lockfile {path}: malformed package key '{key}'"
        raise DependencyLicenseCheckError(message)
    if isinstance(entry, dict):
        resolution = entry.get("resolution")
        if isinstance(resolution, dict):
            res_type = resolution.get("type")
            if res_type is not None and not isinstance(res_type, str):
                message = f"Invalid pnpm lockfile {path}: non-string resolution type for '{key}'"
                raise DependencyLicenseCheckError(message)
            if resolution.get("tarball") is not None or res_type in {"directory", "git"}:
                message = f"Unsupported non-registry pnpm package '{key}' in {relative}"
                raise DependencyLicenseCheckError(message)
    _name, version = parsed
    if (
        version.startswith(("http://", "https://", "git+", "file:", "link:", "workspace:"))
        or "://" in version
    ):
        message = f"Unsupported non-registry pnpm package '{key}' in {relative}"
        raise DependencyLicenseCheckError(message)
    return parsed


def _validate_pnpm_lockfile_version(
    data: dict[object, object],
    path: Path,
    relative: str,
) -> None:
    """Validate that ``lockfileVersion`` uses a supported pnpm lockfile format."""
    raw_version = data.get("lockfileVersion")
    if isinstance(raw_version, bool) or not isinstance(raw_version, str | int | float):
        message = f"Invalid pnpm lockfile {path}: missing or unsupported lockfileVersion"
        raise DependencyLicenseCheckError(message)
    major_part = str(raw_version).strip().split(".", 1)[0]
    if not major_part.isascii() or not major_part.isdigit():
        message = f"Unsupported pnpm lockfileVersion '{raw_version}' in {relative}"
        raise DependencyLicenseCheckError(message)
    major = int(major_part)
    if major < MIN_PNPM_LOCKFILE_MAJOR or major > MAX_PNPM_LOCKFILE_MAJOR:
        message = f"Unsupported pnpm lockfileVersion '{raw_version}' in {relative}"
        raise DependencyLicenseCheckError(message)


def parse_pnpm_lock(path: Path, root: Path) -> list[PackageRef]:
    """Parse pinned packages from a ``pnpm-lock.yaml`` file.

    Args:
        path (Path): Absolute path to ``pnpm-lock.yaml``.
        root (Path): Repository root for relative source reporting.

    Returns:
        list[PackageRef]: Parsed npm package references.

    Raises:
        DependencyLicenseCheckError: If the YAML file cannot be parsed or is malformed.

    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    if not isinstance(data, dict):
        message = f"Invalid pnpm lockfile {path}: expected a YAML mapping"
        raise DependencyLicenseCheckError(message)

    relative = path.relative_to(root).as_posix()
    _validate_pnpm_lockfile_version(data, path, relative)
    packages = data.get("packages")
    if not isinstance(packages, dict):
        message = f"Invalid pnpm lockfile {path}: missing or non-mapping 'packages' section"
        raise DependencyLicenseCheckError(message)

    seen: set[tuple[str, str]] = set()
    refs: list[PackageRef] = []
    for key, entry in packages.items():
        parsed = _parse_pnpm_package_entry(key, entry, path, relative)
        if parsed in seen:
            continue
        seen.add(parsed)
        name, version = parsed
        refs.append(PackageRef(ecosystem="npm", name=name, version=version, source=relative))
    return refs


def _check_apk_repo_override(tokens: Sequence[str], relative: str) -> None:
    """Reject ``apk`` repository override flags that bypass default Alpine indexes."""
    for token in tokens:
        flag = token.split("=", 1)[0]
        if flag in APK_REPO_OPTIONS or token.startswith("-X"):
            message = f"Unsupported apk repository override '{flag}' in {relative}"
            raise DependencyLicenseCheckError(message)


def _validate_apk_arch_value(value: str | None, relative: str) -> str:
    """Validate an explicit ``--arch`` option value."""
    if not value or value.startswith("-"):
        message = f"Missing value for apk --arch option in {relative}"
        raise DependencyLicenseCheckError(message)
    if value not in SUPPORTED_APK_ARCHES:
        message = f"Unsupported apk --arch '{value}' in {relative}"
        raise DependencyLicenseCheckError(message)
    return value


def _extract_apk_arch_override(tokens: Sequence[str], relative: str) -> str | None:
    """Extract an explicit ``--arch`` override from ``apk`` command tokens."""
    arch_override: str | None = None
    index = 0
    while index < len(tokens):
        arg = tokens[index]
        if arg == "--arch":
            value = tokens[index + 1] if index + 1 < len(tokens) else None
            arch_override = _validate_apk_arch_value(value, relative)
            index += 2
            continue
        if arg.startswith("--arch="):
            arch_override = _validate_apk_arch_value(arg.split("=", 1)[1], relative)
        elif arg in APK_VALUE_OPTIONS:
            index += 1
        index += 1
    return arch_override


def _split_apk_package_spec(token: str) -> tuple[str, str] | None:
    """Split an ``apk add`` package spec into ``(name, constraint)``."""
    constraint_match = re.search(r"[<>=~]", token)
    if constraint_match is None:
        return token, ""
    if constraint_match.start() == 0:
        return None
    return token[: constraint_match.start()], token[constraint_match.start() :]


def _iter_apk_operands(tokens: Sequence[str]) -> list[str]:
    """Return non-flag operand tokens from ``apk add`` arguments."""
    operands: list[str] = []
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
        elif token in APK_VALUE_OPTIONS:
            skip_next = True
        elif not token.startswith("-"):
            operands.append(token)
    return operands


def _extract_apk_tokens(
    tokens: Sequence[str],
    version: str,
    relative: str,
    seen: set[tuple[str, str]],
) -> list[PackageRef]:
    """Extract unique ``apk`` package references from ``apk add`` argument tokens."""
    refs: list[PackageRef] = []
    for token in _iter_apk_operands(tokens):
        if token.startswith(".") or "/" in token or token.endswith(".apk"):
            message = f"Unsupported local apk package '{token}' in {relative}"
            raise DependencyLicenseCheckError(message)
        parsed_spec = _split_apk_package_spec(token)
        if parsed_spec is None:
            continue
        pkg_name, constraint = parsed_spec
        ref_version = f"{version}:{constraint}" if constraint else version
        if (pkg_name, ref_version) in seen:
            continue
        seen.add((pkg_name, ref_version))
        refs.append(
            PackageRef(ecosystem="apk", name=pkg_name, version=ref_version, source=relative)
        )
    return refs


def _advance_quote_state(
    char: str,
    *,
    escaped: bool,
    in_single: bool,
    in_double: bool,
) -> tuple[bool, bool, bool, bool]:
    """Advance shell quote and escape state for one character."""
    if escaped:
        return False, in_single, in_double, True
    if in_single:
        return False, char != "'", in_double, True
    if char == "\\":
        return True, False, in_double, True
    if char == '"':
        return False, False, not in_double, True
    if char == "'" and not in_double:
        return False, True, False, True
    return False, in_single, in_double, False


def _scan_backtick_end(text: str, start: int) -> int:
    """Return the index of the closing backtick starting at ``start``."""
    escaped = False
    for index in range(start, len(text)):
        if escaped:
            escaped = False
        elif text[index] == "\\":
            escaped = True
        elif text[index] == "`":
            return index
    raise ValueError(MALFORMED_SHELL_QUOTING_ERROR)


def _scan_dollar_subst_end(text: str, start: int) -> int:
    """Return the index after the closing ``)`` for a ``$(`` substitution."""
    depth = 1
    in_single = False
    in_double = False
    escaped = False
    index = start
    while index < len(text) and depth > 0:
        char = text[index]
        escaped, in_single, in_double, handled = _advance_quote_state(
            char, escaped=escaped, in_single=in_single, in_double=in_double
        )
        if not handled and not in_single and not in_double:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
        index += 1
    if depth != 0:
        raise ValueError(MALFORMED_SHELL_QUOTING_ERROR)
    return index


def _check_shell_substitution(
    cmd_text: str,
    index: int,
    relative: str | None,
) -> int | None:
    """Scan a ``$(...)`` or backtick substitution and reject ``apk`` invocations."""
    char = cmd_text[index]
    if char == "`":
        end = _scan_backtick_end(cmd_text, index + 1)
        if relative is not None and APK_WORD_RE.search(cmd_text[index + 1 : end]):
            message = f"Unsupported shell command substitution with apk in {relative}"
            raise DependencyLicenseCheckError(message)
        return end + 1
    if char == "$" and cmd_text.startswith("$(", index):
        end = _scan_dollar_subst_end(cmd_text, index + 2)
        if relative is not None and APK_WORD_RE.search(cmd_text[index + 2 : end - 1]):
            message = f"Unsupported shell command substitution with apk in {relative}"
            raise DependencyLicenseCheckError(message)
        return end
    return None


def _consume_unquoted_boundary(
    cmd_text: str,
    index: int,
    start: int,
    *,
    at_word_start: bool,
    segments: list[str],
) -> tuple[int, int, bool] | None:
    """Handle unquoted shell comments and command separators."""
    char = cmd_text[index]
    if char == "#" and at_word_start:
        segments.append(cmd_text[start:index])
        newline = cmd_text.find("\n", index)
        if newline == -1:
            return len(cmd_text), len(cmd_text), True
        return newline + 1, newline + 1, True
    if char in {";", "&", "|"}:
        segments.append(cmd_text[start:index])
        doubled = char in {"&", "|"} and index + 1 < len(cmd_text) and cmd_text[index + 1] == char
        next_index = index + (2 if doubled else 1)
        return next_index, next_index, True
    return None


def _lex_shell_segments(cmd_text: str, relative: str | None = None) -> list[str]:
    """Split ``cmd_text`` into unquoted command segments, ignoring shell comments."""
    segments: list[str] = []
    start = 0
    index = 0
    length = len(cmd_text)
    in_single = False
    in_double = False
    escaped = False
    at_word_start = True

    while index < length:
        was_active = escaped or in_single
        char = cmd_text[index]
        escaped, in_single, in_double, handled = _advance_quote_state(
            char, escaped=escaped, in_single=in_single, in_double=in_double
        )
        if handled:
            at_word_start = False
            index += 1
            continue
        if (
            not was_active
            and (subst_end := _check_shell_substitution(cmd_text, index, relative)) is not None
        ):
            at_word_start = False
            index = subst_end
            continue
        if (
            not in_double
            and (
                boundary := _consume_unquoted_boundary(
                    cmd_text, index, start, at_word_start=at_word_start, segments=segments
                )
            )
            is not None
        ):
            index, start, at_word_start = boundary
            continue
        at_word_start = not in_double and char.isspace()
        index += 1

    if escaped or in_single or in_double:
        raise ValueError(MALFORMED_SHELL_QUOTING_ERROR)
    if start < length:
        segments.append(cmd_text[start:])
    return segments


def _split_shell_commands(cmd_text: str, relative: str | None = None) -> list[list[str]]:
    """Split a shell command string into individual command token lists."""
    return [
        tokens
        for seg in _lex_shell_segments(cmd_text, relative)
        if (tokens := shlex.split(seg, comments=True))
    ]


def _expand_dockerfile_args(value: str, build_args: dict[str, str]) -> str:
    """Expand ``ARG`` variable references inside a Dockerfile ``FROM`` instruction."""

    def _replace(match: re.Match[str]) -> str:
        braced_name = match.group(1)
        operator = match.group(2)
        default = match.group(3)
        bare_name = match.group(4)
        name = braced_name or bare_name
        if name is None:
            return match.group(0)
        resolved = build_args.get(name)
        if operator == ":-":
            return resolved or (default or "")
        if operator == "-":
            return resolved if resolved is not None else (default or "")
        return resolved if resolved is not None else match.group(0)

    return re.sub(
        r"\$\{([A-Za-z_]\w*)(?:(:?-)(.*?))?\}|\$([A-Za-z_]\w*)",
        _replace,
        value,
        flags=re.ASCII,
    )


def _record_dockerfile_arg(stripped: str, build_args: dict[str, str]) -> None:
    """Record default values from a global Dockerfile ``ARG`` instruction."""
    if stripped[:3].upper() != "ARG" or len(stripped) < len("ARG ") or not stripped[3].isspace():
        return
    arg_body = stripped[3:].lstrip()
    if not arg_body:
        return
    try:
        tokens = shlex.split(arg_body)
    except ValueError:
        tokens = arg_body.split()
    for token in tokens:
        if "=" not in token:
            continue
        name, val = token.split("=", 1)
        if name:
            build_args[name] = val


def _parse_dockerfile_from(
    stripped: str,
    stage_versions: dict[str, str],
    build_args: dict[str, str],
    resolve_default_arch: Callable[[], str],
    relative: str,
) -> tuple[bool, str | None]:
    """Parse a Dockerfile ``FROM`` instruction and return ``(matched, stage_version)``."""
    from_match = re.match(
        r"^FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?",
        stripped,
        re.IGNORECASE,
    )
    if not from_match:
        return False, None
    raw_image, alias = from_match.group(1), from_match.group(2)
    expanded_line = _expand_dockerfile_args(stripped, build_args)
    expanded_image = _expand_dockerfile_args(raw_image, build_args)
    if expanded_image in stage_versions:
        stage_version: str | None = stage_versions[expanded_image]
    else:
        alpine_match = re.search(r"alpine[:\-]?(\d+\.\d+)", expanded_image, re.IGNORECASE)
        if alpine_match:
            arch = _arch_from_platform_flag(expanded_line, relative) or resolve_default_arch()
            stage_version = f"{alpine_match.group(1)}:{arch}"
        elif "alpine" in expanded_image.lower():
            message = f"Unresolvable Alpine release in Dockerfile FROM '{raw_image}' in {relative}"
            raise DependencyLicenseCheckError(message)
        else:
            stage_version = None
    if alias and stage_version:
        stage_versions[alias] = stage_version
    return True, stage_version


def _tokens_reference_apk(tokens: Sequence[str]) -> bool:
    """Return whether any token invokes ``apk`` (ignoring trailing subshell delimiters)."""
    return any(tok.rstrip(")}") in APK_BINARIES for tok in tokens)


def _check_apk_shell_wrappers(cmd_tokens: Sequence[str], relative: str) -> list[str]:
    """Strip env prefixes and reject unsupported shell wrappers invoking ``apk``."""
    tokens = list(cmd_tokens)
    while tokens and ENV_ASSIGNMENT_RE.match(tokens[0]):
        tokens.pop(0)
    if not tokens:
        return []

    head = tokens[0]
    head_base = Path(head).name
    if head_base in SHELL_BINARIES or head == "eval":
        if any(APK_WORD_RE.search(arg) for arg in tokens[1:]):
            message = f"Unsupported shell wrapper executing apk in {relative}"
            raise DependencyLicenseCheckError(message)
        return []
    if head_base in {"env", "xargs"}:
        if _tokens_reference_apk(tokens[1:]):
            message = f"Unsupported {head_base} wrapper executing apk in {relative}"
            raise DependencyLicenseCheckError(message)
        return []
    is_control = head in SHELL_CONTROL_PREFIXES or head.startswith(("(", "{"))
    if is_control and (head.lstrip("({") in APK_BINARIES or _tokens_reference_apk(tokens[1:])):
        message = f"Unsupported shell control construct wrapping apk in {relative}"
        raise DependencyLicenseCheckError(message)
    return [] if is_control else tokens


def _find_apk_add_index(cmd_tokens: Sequence[str]) -> int | None:
    """Return the index of the ``add`` subcommand in ``apk`` tokens, if present."""
    skip_next = False
    for index, arg in enumerate(cmd_tokens[1:], start=1):
        if skip_next:
            skip_next = False
            continue
        if arg in APK_VALUE_OPTIONS or arg in APK_REPO_OPTIONS:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        if arg == "add":
            return index
        return None
    return None


def _parse_apk_command_tokens(
    cmd_tokens: Sequence[str],
    current_version: str | None,
    relative: str,
    seen: set[tuple[str, str]],
) -> list[PackageRef]:
    """Validate and extract ``apk add`` packages from a single command token list."""
    tokens = _check_apk_shell_wrappers(cmd_tokens, relative)
    if not tokens or tokens[0] not in APK_BINARIES:
        return []
    if any("$" in tok or "`" in tok for tok in tokens[1:]):
        message = f"Unresolvable shell variable or substitution in apk command in {relative}"
        raise DependencyLicenseCheckError(message)
    add_index = _find_apk_add_index(tokens)
    if add_index is None:
        return []
    if current_version is None:
        message = f"Cannot resolve Alpine release for apk add in {relative}"
        raise DependencyLicenseCheckError(message)
    _check_apk_repo_override(tokens[1:], relative)
    arch_override = _extract_apk_arch_override(tokens[1:], relative)
    effective_version = current_version
    if arch_override is not None:
        alpine_version, _, _ = current_version.partition(":")
        effective_version = f"{alpine_version}:{arch_override}"
    return _extract_apk_tokens(tokens[add_index + 1 :], effective_version, relative, seen)


def _parse_exec_apk_run(
    cmd_part: str,
    current_version: str | None,
    relative: str,
    seen: set[tuple[str, str]],
) -> list[PackageRef] | None:
    """Parse an exec-form ``RUN [...]`` instruction, or return ``None`` if not JSON."""
    if not cmd_part.startswith("["):
        return None
    try:
        exec_tokens = json.loads(cmd_part)
    except json.JSONDecodeError:
        return None
    if not isinstance(exec_tokens, list) or not all(isinstance(tok, str) for tok in exec_tokens):
        return None
    return _parse_apk_command_tokens(exec_tokens, current_version, relative, seen)


def _parse_shell_apk_run(
    cmd_part: str,
    current_version: str | None,
    relative: str,
    seen: set[tuple[str, str]],
) -> list[PackageRef]:
    """Parse a shell-form ``RUN`` instruction for ``apk add`` commands."""
    try:
        commands = _split_shell_commands(cmd_part, relative)
    except ValueError as error:
        if APK_WORD_RE.search(cmd_part):
            message = f"Unparseable shell command containing apk in {relative}"
            raise DependencyLicenseCheckError(message) from error
        commands = [seg.split() for seg in re.split(r"&&|\|\||;", cmd_part)]
    refs: list[PackageRef] = []
    for cmd_tokens in commands:
        refs.extend(_parse_apk_command_tokens(cmd_tokens, current_version, relative, seen))
    return refs


def _extract_run_command(stripped: str) -> str | None:
    """Return the command portion of a Dockerfile ``RUN`` instruction, stripping flags."""
    if stripped[:3].upper() != "RUN" or len(stripped) < len("RUN ") or not stripped[3].isspace():
        return None
    rest = stripped[3:].lstrip()
    while rest.startswith("--"):
        parts = rest.split(None, 1)
        rest = parts[1].lstrip() if len(parts) > 1 else ""
    return rest


def parse_dockerfile_apk(path: Path, root: Path) -> list[PackageRef]:
    """Parse Alpine ``apk add`` packages from a ``Dockerfile``.

    Args:
        path (Path): Absolute path to the Dockerfile.
        root (Path): Repository root for relative source reporting.

    Returns:
        list[PackageRef]: Parsed Alpine ``apk`` package references.

    Raises:
        DependencyLicenseCheckError: If the file cannot be read or an Alpine release,
            architecture, shell wrapper, or repository override is unsupported.

    """
    relative = path.relative_to(root).as_posix()
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        message = f"Failed to read {relative}: {error}"
        raise DependencyLicenseCheckError(message) from error
    non_comment_lines = [
        line for line in raw_text.splitlines() if not line.lstrip().startswith("#")
    ]
    joined = re.sub(r"\\\r?\n", " ", "\n".join(non_comment_lines))
    build_args: dict[str, str] = {}
    stage_versions: dict[str, str] = {}
    current_version: str | None = None
    seen_from = False
    seen: set[tuple[str, str]] = set()
    refs: list[PackageRef] = []
    default_arch_cache: str | None = None

    def _resolve_default_arch() -> str:
        nonlocal default_arch_cache
        if default_arch_cache is None:
            default_arch_cache = _default_apk_arch()
        return default_arch_cache

    for line in joined.splitlines():
        stripped = line.strip()
        if not seen_from and re.match(r"^ARG\s+", stripped, re.IGNORECASE):
            _record_dockerfile_arg(stripped, build_args)
            continue
        is_from, next_version = _parse_dockerfile_from(
            stripped, stage_versions, build_args, _resolve_default_arch, relative
        )
        if is_from:
            seen_from = True
            current_version = next_version
            continue
        cmd_part = _extract_run_command(stripped)
        if cmd_part is None:
            continue
        exec_refs = _parse_exec_apk_run(cmd_part, current_version, relative, seen)
        if exec_refs is not None:
            refs.extend(exec_refs)
            continue
        refs.extend(_parse_shell_apk_run(cmd_part, current_version, relative, seen))
    return refs


def normalize_license_expression(raw_expr: str, aliases: dict[str, str]) -> str:
    """Normalize a raw license string using policy aliases.

    Args:
        raw_expr (str): Raw license expression from registry metadata.
        aliases (dict[str, str]): Mapping from non-SPDX aliases to SPDX IDs.

    Returns:
        str: Normalized license expression.

    """
    cleaned = raw_expr.strip()
    if not cleaned:
        return "UNKNOWN"
    if cleaned in aliases:
        return aliases[cleaned]
    if "/" in cleaned and " " not in cleaned:
        parts = [aliases.get(part.strip(), part.strip()) for part in cleaned.split("/")]
        return " OR ".join(parts)
    return cleaned


class _SpdxParseError(ValueError):
    """Invalid SPDX license expression error."""


class _SpdxParser:
    """Recursive-descent parser and evaluator for SPDX license expressions."""

    def __init__(
        self,
        tokens: list[str],
        allowed: frozenset[str],
        aliases: dict[str, str],
    ) -> None:
        """Initialize the SPDX parser.

        Args:
            tokens (list[str]): Tokenized SPDX license expression.
            allowed (frozenset[str]): Allowed SPDX license identifiers.
            aliases (dict[str, str]): Mapping from non-SPDX aliases to SPDX IDs.

        """
        self._tokens = tokens
        self._allowed = allowed
        self._aliases = aliases
        self._pos = 0
        self._depth = 0

    def _peek(self) -> str | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _consume(self) -> str:
        sym = self._tokens[self._pos]
        self._pos += 1
        return sym

    def parse(self) -> bool:
        """Parse and evaluate the complete token stream."""
        if not self._tokens:
            raise _SpdxParseError
        result = self._parse_or()
        if self._pos != len(self._tokens):
            raise _SpdxParseError
        return result

    def _parse_or(self) -> bool:
        result = self._parse_and()
        while self._peek() == "OR":
            self._consume()
            right = self._parse_and()
            result = result or right
        return result

    def _parse_and(self) -> bool:
        result = self._parse_atom()
        while self._peek() == "AND":
            self._consume()
            right = self._parse_atom()
            result = result and right
        return result

    def _parse_atom(self) -> bool:
        sym = self._peek()
        if sym is None or sym in {"AND", "OR", "WITH", ")"}:
            raise _SpdxParseError
        if sym == "(":
            if self._depth >= MAX_SPDX_NESTING_DEPTH:
                raise _SpdxParseError
            self._consume()
            self._depth += 1
            try:
                inner = self._parse_or()
            finally:
                self._depth -= 1
            if self._peek() != ")":
                raise _SpdxParseError
            self._consume()
            return inner
        return self._parse_identifier()

    def _parse_identifier(self) -> bool:
        lic_parts: list[str] = [self._consume()]
        while (nxt := self._peek()) is not None and nxt not in {"AND", "OR", "WITH", "(", ")"}:
            lic_parts.append(self._consume())
        base_id = self._aliases.get(" ".join(lic_parts), " ".join(lic_parts))
        if base_id.strip().upper() in RESERVED_UNALLOWABLE_LICENSES:
            return False
        if base_id not in self._allowed and not SPDX_IDENTIFIER_RE.match(base_id):
            raise _SpdxParseError
        if self._peek() == "WITH":
            self._consume()
            exc = self._peek()
            if exc is None or exc in {"AND", "OR", "WITH", "(", ")"}:
                raise _SpdxParseError
            exc_id = self._consume()
            if (
                not SPDX_IDENTIFIER_RE.match(exc_id)
                or exc_id.strip().upper() in RESERVED_UNALLOWABLE_LICENSES
            ):
                raise _SpdxParseError
            full_id = f"{base_id} WITH {exc_id}"
            return full_id in self._allowed
        return base_id in self._allowed


def is_license_allowed(expr: str, policy: LicensePolicy) -> bool:
    """Return whether a license expression satisfies the compliance policy."""
    normalized = normalize_license_expression(expr, policy.aliases)
    if normalized.strip().upper() in RESERVED_UNALLOWABLE_LICENSES:
        return False
    if normalized in policy.allowed_licenses:
        return True
    tokens = SPDX_TOKEN_RE.findall(normalized)
    try:
        return _SpdxParser(tokens, policy.allowed_licenses, policy.aliases).parse()
    except _SpdxParseError:
        return False


class DependencyLicenseChecker:
    """Third-party dependency license checker."""

    def __init__(
        self,
        root: Path,
        *,
        fetcher: MetadataFetcher | None = None,
        path_lister: Callable[[Path], list[str]] | None = None,
        max_workers: int = DEFAULT_MAX_WORKERS,
    ) -> None:
        """Initialize the dependency license checker.

        Args:
            root (Path): Repository root directory.
            fetcher (MetadataFetcher, optional): Custom registry license fetcher.
                Defaults to ``None`` (uses PyPI/npm HTTPS registries).
            path_lister (Callable[[Path], list[str]], optional): Custom repository file lister.
                Defaults to ``None`` (uses ``git ls-files``).
            max_workers (int, optional): Concurrent metadata fetch workers.
                Defaults to 32.

        """
        self.root = root
        self._fetcher = fetcher or fetch_package_license
        self._path_lister = path_lister
        self.max_workers = max_workers

    def list_repository_paths(self) -> list[str]:
        """Return git-tracked and unignored untracked paths under the repository root.

        Returns:
            list[str]: Relative POSIX paths in the repository.

        Raises:
            DependencyLicenseCheckError: If ``git ls-files`` cannot run.

        """
        if self._path_lister is not None:
            return self._path_lister(self.root)
        try:
            completed = subprocess.run(  # noqa: S603
                [  # noqa: S607
                    "git",
                    "-c",
                    f"safe.directory={self.root}",
                    "ls-files",
                    "-z",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                ],
                cwd=self.root,
                check=True,
                capture_output=True,
            )
        except FileNotFoundError as error:
            message = "git is required for the dependency license check"
            raise DependencyLicenseCheckError(message) from error
        except subprocess.CalledProcessError as error:
            detail = error.stderr.decode("utf-8", errors="replace").strip() or str(error)
            message = f"git ls-files failed: {detail}"
            raise DependencyLicenseCheckError(message) from error
        try:
            stdout_text = completed.stdout.decode("utf-8")
        except UnicodeDecodeError as error:
            message = f"git ls-files output contains invalid UTF-8 paths: {error}"
            raise DependencyLicenseCheckError(message) from error
        return [path for path in stdout_text.split("\0") if path]

    def collect_packages(self) -> tuple[list[str], list[PackageRef]]:
        """Discover dependency manifests and parse all pinned packages.

        Returns:
            tuple[list[str], list[PackageRef]]: Manifest relative paths and parsed packages.

        Raises:
            DependencyLicenseCheckError: If no manifests are found or parsing fails.

        """
        manifests: list[str] = []
        packages: list[PackageRef] = []
        for relative in sorted(self.list_repository_paths()):
            path = self.root / relative
            if not path.is_file():
                continue
            if path.name == "poetry.lock":
                manifests.append(relative)
                packages.extend(parse_poetry_lock(path, self.root))
            elif path.name == "pnpm-lock.yaml":
                manifests.append(relative)
                packages.extend(parse_pnpm_lock(path, self.root))
            elif path.suffix == ".txt" and path.parent.name == "requirements":
                manifests.append(relative)
                packages.extend(parse_requirements_txt(path, self.root))
            elif path.name == "Dockerfile" or path.name.startswith("Dockerfile."):
                apk_packages = parse_dockerfile_apk(path, self.root)
                if apk_packages:
                    manifests.append(relative)
                    packages.extend(apk_packages)

        if not manifests:
            message = "No dependency lockfiles or requirements manifests found"
            raise DependencyLicenseCheckError(message)
        return manifests, packages

    def resolve_licenses(self, packages: Sequence[PackageRef]) -> dict[tuple[str, str, str], str]:
        """Resolve licenses for unique ``(ecosystem, name, version)`` tuples concurrently.

        Args:
            packages (Sequence[PackageRef]): Discovered package references.

        Returns:
            dict[tuple[str, str, str], str]: Mapping to resolved license expression.

        """
        unique_coords = sorted({(pkg.ecosystem, pkg.name, pkg.version) for pkg in packages})
        apk_scan_failures: dict[tuple[str, str], str] = {}

        def _fetch_one(coord: tuple[str, str, str]) -> tuple[tuple[str, str, str], str]:
            ecosystem, name, version = coord
            prev_failures = getattr(_THREAD_LOCAL, "apk_scan_failures", None)
            _THREAD_LOCAL.apk_scan_failures = apk_scan_failures
            try:
                lic = self._fetcher(ecosystem, name, version)
            except DependencyLicenseCheckError as error:
                logger.warning("Could not resolve %s:%s@%s: %s", ecosystem, name, version, error)
                lic = FETCH_FAILED
            finally:
                if prev_failures is None:
                    if hasattr(_THREAD_LOCAL, "apk_scan_failures"):
                        delattr(_THREAD_LOCAL, "apk_scan_failures")
                else:
                    _THREAD_LOCAL.apk_scan_failures = prev_failures
            return coord, lic

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                return dict(pool.map(_fetch_one, unique_coords))
        finally:
            close_https_connections()

    @staticmethod
    def _is_package_exempted(pkg: PackageRef, expr: str, policy: LicensePolicy) -> bool:
        """Return whether a package is covered by an explicit policy exception."""
        exception = policy.exceptions.get(pkg.key)
        if exception is None:
            return False
        expected_version = exception.get("version")
        if expected_version is not None and pkg.version != expected_version:
            return False
        expected = exception["license"]
        if expr == FETCH_FAILED:
            return expected == FETCH_FAILED
        return normalize_license_expression(expr, policy.aliases) == normalize_license_expression(
            expected, policy.aliases
        )

    def evaluate(
        self,
        packages: Sequence[PackageRef],
        resolved: dict[tuple[str, str, str], str],
        policy: LicensePolicy,
    ) -> list[LicenseViolation]:
        """Evaluate resolved package licenses against the compliance policy.

        Args:
            packages (Sequence[PackageRef]): Parsed package references.
            resolved (dict[tuple[str, str, str], str]): Resolved license expressions.
            policy (LicensePolicy): Loaded compliance policy.

        Returns:
            list[LicenseViolation]: All policy violations found.

        """
        grouped: dict[tuple[str, str, str, str], tuple[PackageRef, list[str]]] = {}
        for pkg in packages:
            expr = resolved.get((pkg.ecosystem, pkg.name, pkg.version), FETCH_FAILED)
            if expr != FETCH_FAILED and is_license_allowed(expr, policy):
                continue
            if self._is_package_exempted(pkg, expr, policy):
                continue
            reason = (
                "Registry metadata lookup failed"
                if expr == FETCH_FAILED
                else f"License '{expr}' is not in allowed_licenses"
            )
            group_key = (pkg.key, pkg.version, expr, reason)
            if group_key not in grouped:
                grouped[group_key] = (pkg, [pkg.source])
            elif pkg.source not in grouped[group_key][1]:
                grouped[group_key][1].append(pkg.source)

        return [
            LicenseViolation(
                package=first_pkg,
                license_expr=expr,
                reason=reason,
                sources=tuple(sorted(sources)),
            )
            for (_pkg_key, _version, expr, reason), (first_pkg, sources) in grouped.items()
        ]

    def check(self) -> None:
        """Run the full dependency license compliance check.

        Raises:
            DependencyLicenseCheckError: If policy loading, parsing, or compliance fails.

        """
        policy = LicensePolicy.from_file(self.root / ALLOWLIST_NAME)
        manifests, packages = self.collect_packages()
        logger.info(
            "Scanning %s packages across %s dependency manifests...",
            len(packages),
            len(manifests),
        )
        try:
            resolved = self.resolve_licenses(packages)
        finally:
            close_https_connections()
        violations = self.evaluate(packages, resolved, policy)
        if violations:
            for violation in violations:
                source_list = ", ".join(violation.sources or (violation.package.source,))
                logger.error(
                    "%s %s@%s (%s): %s",
                    source_list,
                    violation.package.name,
                    violation.package.version,
                    violation.package.ecosystem,
                    violation.reason,
                )
            message = f"Dependency license check failed with {len(violations)} violation(s)."
            raise DependencyLicenseCheckError(message, exit_code=1)
        logger.info("Dependency license check passed (%s packages verified).", len(packages))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the dependency license check and return the process exit code.

    Args:
        argv (Sequence[str], optional): CLI arguments. Defaults to ``None``.

    Returns:
        int: Exit code (0 on success, non-zero on failure).

    """
    parser = argparse.ArgumentParser(
        description="Check third-party dependency licenses against the allowlist policy.",
    )
    parser.add_argument(
        "--repository-root",
        type=Path,
        help="Repository root (default: current directory)",
    )
    parser.add_argument(
        "--paths-from-stdin",
        action="store_true",
        help="Read NUL-delimited repository paths from stdin instead of running git",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    root = args.repository_root if args.repository_root is not None else Path.cwd()
    path_lister: Callable[[Path], list[str]] | None = None
    try:
        if args.paths_from_stdin:
            try:
                stdin_text = sys.stdin.buffer.read().decode("utf-8")
            except UnicodeDecodeError as error:
                message = f"Invalid UTF-8 path in --paths-from-stdin input: {error}"
                raise DependencyLicenseCheckError(message) from error
            stdin_paths = [path for path in stdin_text.split("\0") if path]

            def _stdin_path_lister(_root: Path) -> list[str]:
                return stdin_paths

            path_lister = _stdin_path_lister
        DependencyLicenseChecker(root.resolve(), path_lister=path_lister).check()
    except DependencyLicenseCheckError as error:
        logger.exception("Dependency license check failed")
        return error.exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
