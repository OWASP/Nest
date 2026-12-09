"""Third-party dependency license compliance check."""

from __future__ import annotations

import argparse
import concurrent.futures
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
import tomllib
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
HTTP_NOT_FOUND = 404
FETCH_FAILED = "FETCH_FAILED"
AMBIGUOUS_INLINE_LICENSES = frozenset(
    {"UNKNOWN", "OTHER", "DUAL LICENSE", "DUAL-LICENSE", "OTHER/PROPRIETARY LICENSE"}
)

PYPI_URL_TEMPLATE = "https://pypi.org/pypi/{name}/{version}/json"
NPM_URL_TEMPLATE = "https://registry.npmjs.org/{name}/{version}"
ALPINE_APKINDEX_URL_TEMPLATE = (
    "https://dl-cdn.alpinelinux.org/alpine/v{version}/{repo}/{arch}/APKINDEX.tar.gz"
)
ALPINE_REPOS = ("main", "community")
APK_VALUE_OPTIONS = frozenset(
    {
        "--arch",
        "--keys-dir",
        "--root",
        "--virtual",
        "--wait",
        "-p",
        "-t",
    }
)
APK_REPO_OPTIONS = frozenset({"--repository", "--repositories-file", "-X"})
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
SHELL_SEGMENT_TOKEN_RE = re.compile(
    r"""'[^']*'|"[^"\\]*(?:\\.[^"\\]*)*"|\\.|(?:(?<=^)|(?<=[\s;&|]))#[^\n]*|(&&|\|\||[;&|])|[^'"\\;&|\s]+|\s+"""
)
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


def _validate_exception_entry(
    raw_key: object,
    entry: object,
    path: Path,
) -> tuple[str, dict[str, str]]:
    """Validate a single policy exception entry and return its canonical key."""
    if not isinstance(raw_key, str) or ":" not in raw_key:
        message = f"Policy {path} exception key must be '<ecosystem>:<name>': {raw_key}"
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
    ecosystem, pkg_name = raw_key.split(":", 1)
    return _canonical_package_key(ecosystem.lower(), pkg_name), entry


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
        except (OSError, json.JSONDecodeError) as error:
            message = f"Invalid license policy file {path}: {error}"
            raise DependencyLicenseCheckError(message) from error

        if not isinstance(raw, dict):
            message = f"Policy {path} must be a JSON object"
            raise DependencyLicenseCheckError(message)

        allowed = raw.get("allowed_licenses")
        if not isinstance(allowed, list) or not all(isinstance(x, str) for x in allowed):
            message = f"Policy {path} must define a string list 'allowed_licenses'"
            raise DependencyLicenseCheckError(message)

        aliases = raw.get("aliases", {})
        if not isinstance(aliases, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in aliases.items()
        ):
            message = f"Policy {path} 'aliases' must be a string mapping"
            raise DependencyLicenseCheckError(message)

        return cls(
            allowed_licenses=frozenset(allowed),
            aliases=aliases,
            exceptions=_parse_exceptions(raw.get("exceptions", {}), path),
        )


MetadataFetcher = Callable[[str, str, str], str]


def _get_https_connection(host: str) -> http.client.HTTPSConnection:
    """Return a thread-local keep-alive HTTPS connection for ``host``."""
    connections: dict[str, http.client.HTTPSConnection] = getattr(_THREAD_LOCAL, "connections", {})
    if not hasattr(_THREAD_LOCAL, "connections"):
        _THREAD_LOCAL.connections = connections
    conn = connections.get(host)
    if conn is None:
        conn = http.client.HTTPSConnection(host, timeout=DEFAULT_TIMEOUT_SECONDS)
        connections[host] = conn
    return conn


def default_fetch_json(url: str) -> dict[str, object]:
    """Fetch and decode JSON from an HTTPS registry endpoint.

    Args:
        url (str): HTTPS URL to request.

    Returns:
        dict[str, object]: Decoded JSON payload.

    Raises:
        DependencyLicenseCheckError: If the URL scheme is invalid or the request fails.

    """
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        message = f"Refusing non-HTTPS registry URL: {url}"
        raise DependencyLicenseCheckError(message)

    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    try:
        conn = _get_https_connection(parsed.netloc)
        try:
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
        except (http.client.HTTPException, OSError):
            conn.close()
            _THREAD_LOCAL.connections.pop(parsed.netloc, None)
            conn = _get_https_connection(parsed.netloc)
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()

        body = response.read()
        if response.status == HTTP_NOT_FOUND:
            message = f"Registry metadata not found (404): {url}"
            raise DependencyLicenseCheckError(message)
        if response.status != HTTP_OK:
            message = f"Registry HTTP error {response.status} for {url}"
            raise DependencyLicenseCheckError(message)
        decoded = json.loads(body.decode("utf-8"))
    except (
        http.client.HTTPException,
        OSError,
        json.JSONDecodeError,
        UnicodeDecodeError,
    ) as error:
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
    if machine in {"aarch64", "arm64"}:
        return "aarch64"
    return "x86_64"


def _arch_from_platform_flag(from_line: str) -> str | None:
    """Extract an Alpine architecture from a ``FROM --platform=...`` flag if present."""
    match = re.search(r"--platform=(\S+)", from_line, re.IGNORECASE)
    if not match:
        return None
    target = match.group(1).lower()
    if "arm64" in target or "aarch64" in target:
        return "aarch64"
    if "amd64" in target or "x86_64" in target:
        return "x86_64"
    return None


def _fetch_apk_index_text(url: str) -> str:
    """Fetch and extract the ``APKINDEX`` text from an Alpine repository archive."""
    parsed = urlsplit(url)
    headers = {"User-Agent": USER_AGENT}
    try:
        conn = _get_https_connection(parsed.netloc)
        try:
            conn.request("GET", parsed.path, headers=headers)
            response = conn.getresponse()
        except (http.client.HTTPException, OSError):
            conn.close()
            _THREAD_LOCAL.connections.pop(parsed.netloc, None)
            conn = _get_https_connection(parsed.netloc)
            conn.request("GET", parsed.path, headers=headers)
            response = conn.getresponse()

        body = response.read()
        if response.status != HTTP_OK:
            message = f"Alpine APKINDEX HTTP error {response.status} for {url}"
            raise DependencyLicenseCheckError(message)
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
            try:
                member = archive.extractfile("APKINDEX")
            except KeyError as error:
                message = f"Missing APKINDEX entry in {url}"
                raise DependencyLicenseCheckError(message) from error
            if member is None:
                message = f"Missing APKINDEX entry in {url}"
                raise DependencyLicenseCheckError(message)
            index_bytes = member.read()
    except (http.client.HTTPException, OSError, tarfile.TarError, EOFError) as error:
        message = f"Failed to fetch Alpine APKINDEX from {url}: {error}"
        raise DependencyLicenseCheckError(message) from error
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
    suffixes: tuple[tuple[int, int], ...]
    extra: str
    rev: int


def _parse_apk_version(raw: str) -> _ApkVersion:
    """Parse an Alpine package version string according to ``apk`` ordering rules."""
    base, rev_sep, rev_part = raw.rpartition("-r")
    if rev_sep and rev_part.isdigit():
        rev = int(rev_part)
    else:
        base = raw
        rev = 0
    match = re.match(
        r"^([0-9]+(?:\.[0-9]+)*)([a-z])?"
        r"((?:_(?:alpha|beta|pre|rc|cvs|svn|git|hg|p)[0-9]*)*)(.*)$",
        base,
    )
    if not match:
        return _ApkVersion(nums=(), letter="", suffixes=(), extra=base, rev=rev)
    nums = tuple(match.group(1).split("."))
    letter = match.group(2) or ""
    raw_suffixes = match.group(3)
    suffixes = tuple(
        (APK_VERSION_SUFFIX_RANKS[tag], int(num) if num else 0)
        for tag, num in re.findall(
            r"_(alpha|beta|pre|rc|cvs|svn|git|hg|p)([0-9]*)",
            raw_suffixes,
        )
    )
    return _ApkVersion(
        nums=nums,
        letter=letter,
        suffixes=suffixes,
        extra=match.group(4),
        rev=rev,
    )


def _compare_apk_num_part(lhs_part: str, rhs_part: str) -> int:
    """Compare a single dotted APK numeric token."""
    if lhs_part.startswith("0") or rhs_part.startswith("0"):
        return (lhs_part > rhs_part) - (lhs_part < rhs_part)
    lhs_val, rhs_val = int(lhs_part), int(rhs_part)
    return (lhs_val > rhs_val) - (lhs_val < rhs_val)


def _compare_apk_nums(lhs_nums: tuple[str, ...], rhs_nums: tuple[str, ...]) -> int:
    """Compare dotted APK numeric tokens preserving leading-zero fractional order."""
    for lhs_part, rhs_part in zip(lhs_nums, rhs_nums, strict=False):
        part_cmp = _compare_apk_num_part(lhs_part, rhs_part)
        if part_cmp:
            return part_cmp
    return (len(lhs_nums) > len(rhs_nums)) - (len(lhs_nums) < len(rhs_nums))


def _compare_apk_suffixes(
    lhs_suffixes: tuple[tuple[int, int], ...],
    rhs_suffixes: tuple[tuple[int, int], ...],
) -> int:
    """Compare Alpine version suffix sequences with ``(0, 0)`` padding."""
    max_suffixes = max(len(lhs_suffixes), len(rhs_suffixes))
    for index in range(max_suffixes):
        lhs_suffix = lhs_suffixes[index] if index < len(lhs_suffixes) else (0, 0)
        rhs_suffix = rhs_suffixes[index] if index < len(rhs_suffixes) else (0, 0)
        if lhs_suffix != rhs_suffix:
            return (lhs_suffix > rhs_suffix) - (lhs_suffix < rhs_suffix)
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
        or (lhs.rev > rhs.rev) - (lhs.rev < rhs.rev)
    )


def _apk_prefix_match(installed_ver: str, target: str) -> bool:
    """Return whether ``installed_ver`` matches Alpine ``~`` prefix ``target``."""
    if installed_ver == target:
        return True
    lhs = _parse_apk_version(installed_ver)
    rhs = _parse_apk_version(target)
    if not rhs.nums or rhs.extra:
        return False
    if re.search(r"-r[0-9]+$", target):
        return lhs == rhs
    if rhs.suffixes:
        return (
            lhs.nums == rhs.nums
            and lhs.letter == rhs.letter
            and lhs.suffixes[: len(rhs.suffixes)] == rhs.suffixes
        )
    if rhs.letter:
        return lhs.nums == rhs.nums and lhs.letter == rhs.letter
    return lhs.nums[: len(rhs.nums)] == rhs.nums


def _apk_version_satisfies(installed_ver: str, constraint: str) -> bool:
    """Return whether ``installed_ver`` satisfies an Alpine ``apk`` version constraint."""
    op_match = re.match(r"^(>=|<=|==|=~|>~|<~|[=<>~])(.+)$", constraint)
    if not op_match or not installed_ver:
        return False
    op, target = op_match.group(1), op_match.group(2)
    if op in {"=", "=="}:
        return installed_ver == target
    if op in {"~", "=~"}:
        return _apk_prefix_match(installed_ver, target)
    cmp_result = _compare_apk_versions(installed_ver, target)
    if op == ">~":
        return _apk_prefix_match(installed_ver, target) or cmp_result > 0
    if op == "<~":
        return _apk_prefix_match(installed_ver, target) or cmp_result < 0
    comparisons = {
        ">=": cmp_result >= 0,
        "<=": cmp_result <= 0,
        ">": cmp_result > 0,
        "<": cmp_result < 0,
    }
    return comparisons[op]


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
        cached = _APK_INDEX_CACHE.get(cache_key)
        if cached is not None:
            return cached
        if scan_failures is not None and cache_key in scan_failures:
            raise DependencyLicenseCheckError(scan_failures[cache_key])
        version_lock = _APK_INDEX_VERSION_LOCKS.setdefault(cache_key, threading.Lock())

    with version_lock:
        with _APK_INDEX_LOCK:
            cached = _APK_INDEX_CACHE.get(cache_key)
            if cached is not None:
                return cached
            if scan_failures is not None and cache_key in scan_failures:
                raise DependencyLicenseCheckError(scan_failures[cache_key])

        licenses: dict[str, tuple[str, str]] = {}
        provides_licenses: dict[str, tuple[str, str]] = {}
        try:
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
        except DependencyLicenseCheckError as error:
            if scan_failures is not None:
                with _APK_INDEX_LOCK:
                    scan_failures[cache_key] = str(error)
            raise

        merged = {**provides_licenses, **licenses}
        with _APK_INDEX_LOCK:
            _APK_INDEX_CACHE[cache_key] = merged
        return merged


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
    arch = raw_arch or None

    if arch:
        try:
            index = index_fetcher(alpine_version, arch)  # type: ignore[call-arg]
        except TypeError:
            index = index_fetcher(alpine_version)  # type: ignore[call-arg]
    else:
        index = index_fetcher(alpine_version)  # type: ignore[call-arg]

    entry = index.get(name)
    if entry is None:
        return "UNKNOWN"
    if isinstance(entry, tuple):
        index_ver, lic = entry
        if constraint and not _apk_version_satisfies(index_ver, constraint):
            message = (
                f"Alpine APKINDEX version '{index_ver}' does not satisfy "
                f"'{name}{constraint}' for v{alpine_version}"
            )
            raise DependencyLicenseCheckError(message)
        return lic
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
    except (OSError, tomllib.TOMLDecodeError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    relative = path.relative_to(root).as_posix()
    raw_packages = data.get("package", [])
    if not isinstance(raw_packages, list) or not all(
        isinstance(pkg, dict) and "name" in pkg and "version" in pkg for pkg in raw_packages
    ):
        message = f"Invalid Poetry package table in {relative}"
        raise DependencyLicenseCheckError(message)

    refs: list[PackageRef] = []
    for pkg in raw_packages:
        pkg_source = pkg.get("source")
        if pkg_source is not None:
            source_type = pkg_source.get("type") if isinstance(pkg_source, dict) else None
            if source_type != "pypi":
                message = (
                    f"Unsupported Poetry source '{source_type}' for {pkg['name']} in {relative}"
                )
                raise DependencyLicenseCheckError(message)
        refs.append(
            PackageRef(
                ecosystem="pypi",
                name=str(pkg["name"]),
                version=str(pkg["version"]),
                source=relative,
            )
        )
    return refs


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
    include_path = (containing_file.parent / target).resolve()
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
    joined_lines = _join_requirement_lines(resolved_path.read_text(encoding="utf-8").splitlines())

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
        if isinstance(resolution, dict) and resolution.get("tarball") is not None:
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
    except (OSError, yaml.YAMLError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    if not isinstance(data, dict):
        message = f"Invalid pnpm lockfile {path}: expected a YAML mapping"
        raise DependencyLicenseCheckError(message)

    relative = path.relative_to(root).as_posix()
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


def _extract_apk_tokens(
    tokens: Sequence[str],
    version: str,
    relative: str,
    seen: set[tuple[str, str]],
) -> list[PackageRef]:
    """Extract unique ``apk`` package references from ``apk add`` argument tokens."""
    refs: list[PackageRef] = []
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token in APK_VALUE_OPTIONS:
            skip_next = True
            continue
        if token.startswith("-"):
            continue
        if token.startswith(".") or "/" in token or token.endswith(".apk"):
            message = f"Unsupported local apk package '{token}' in {relative}"
            raise DependencyLicenseCheckError(message)
        match = re.match(r"^([^<>=~]+)(.*)$", token)
        if not match:
            continue
        pkg_name, constraint = match.group(1), match.group(2)
        ref_version = f"{version}:{constraint}" if constraint else version
        if (pkg_name, ref_version) in seen:
            continue
        seen.add((pkg_name, ref_version))
        refs.append(
            PackageRef(ecosystem="apk", name=pkg_name, version=ref_version, source=relative)
        )
    return refs


def _split_shell_commands(cmd_text: str) -> list[list[str]]:
    """Split a shell command string into individual command token lists."""
    segments: list[str] = []
    start = 0
    pos = 0
    for match in SHELL_SEGMENT_TOKEN_RE.finditer(cmd_text):
        if match.start() != pos:
            message = "Malformed shell quoting"
            raise ValueError(message)
        pos = match.end()
        if match.group(1):
            segments.append(cmd_text[start : match.start()])
            start = pos
    if pos != len(cmd_text):
        message = "Malformed shell quoting"
        raise ValueError(message)
    segments.append(cmd_text[start:])
    return [tokens for seg in segments if (tokens := shlex.split(seg, comments=True))]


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
        r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?-)(.*?))?\}|\$([A-Za-z_][A-Za-z0-9_]*)",
        _replace,
        value,
    )


def _record_dockerfile_arg(stripped: str, build_args: dict[str, str]) -> None:
    """Record default values from a global Dockerfile ``ARG`` instruction."""
    arg_match = re.match(r"^ARG\s+(.+)$", stripped, re.IGNORECASE)
    if not arg_match:
        return
    try:
        tokens = shlex.split(arg_match.group(1))
    except ValueError:
        tokens = arg_match.group(1).split()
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
    default_arch: str,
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
            arch = _arch_from_platform_flag(expanded_line) or default_arch
            stage_version = f"{alpine_match.group(1)}:{arch}"
        elif "alpine" in expanded_image.lower():
            message = f"Unresolvable Alpine release in Dockerfile FROM '{raw_image}' in {relative}"
            raise DependencyLicenseCheckError(message)
        else:
            stage_version = None
    if alias and stage_version:
        stage_versions[alias] = stage_version
    return True, stage_version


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
    if not cmd_tokens or cmd_tokens[0] not in {"apk", "/sbin/apk"}:
        return []
    add_index = _find_apk_add_index(cmd_tokens)
    if add_index is None:
        return []
    if current_version is None:
        message = f"Cannot resolve Alpine release for apk add in {relative}"
        raise DependencyLicenseCheckError(message)
    _check_apk_repo_override(cmd_tokens[1:], relative)
    arch_override = _extract_apk_arch_override(cmd_tokens[1:], relative)
    effective_version = current_version
    if arch_override is not None:
        alpine_version, _, _ = current_version.partition(":")
        effective_version = f"{alpine_version}:{arch_override}"
    return _extract_apk_tokens(cmd_tokens[add_index + 1 :], effective_version, relative, seen)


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
        commands = _split_shell_commands(cmd_part)
    except ValueError:
        commands = [seg.split() for seg in re.split(r"&&|\|\||;", cmd_part)]
    refs: list[PackageRef] = []
    for cmd_tokens in commands:
        refs.extend(_parse_apk_command_tokens(cmd_tokens, current_version, relative, seen))
    return refs


def parse_dockerfile_apk(path: Path, root: Path) -> list[PackageRef]:
    """Parse Alpine ``apk add`` packages from a ``Dockerfile``.

    Args:
        path (Path): Absolute path to the Dockerfile.
        root (Path): Repository root for relative source reporting.

    Returns:
        list[PackageRef]: Parsed Alpine ``apk`` package references.

    Raises:
        DependencyLicenseCheckError: If an Alpine release, architecture, or repository
            override is unsupported or unresolvable.

    """
    non_comment_lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    joined = re.sub(r"\\\r?\n", " ", "\n".join(non_comment_lines))
    relative = path.relative_to(root).as_posix()
    build_args: dict[str, str] = {}
    stage_versions: dict[str, str] = {}
    current_version: str | None = None
    seen_from = False
    seen: set[tuple[str, str]] = set()
    refs: list[PackageRef] = []
    default_arch = _default_apk_arch()

    for line in joined.splitlines():
        stripped = line.strip()
        if not seen_from and re.match(r"^ARG\s+", stripped, re.IGNORECASE):
            _record_dockerfile_arg(stripped, build_args)
            continue
        is_from, next_version = _parse_dockerfile_from(
            stripped, stage_versions, build_args, default_arch, relative
        )
        if is_from:
            seen_from = True
            current_version = next_version
            continue
        run_match = re.match(r"^RUN\s+(?:--\S+\s+)*(.*)$", stripped, re.IGNORECASE)
        if not run_match:
            continue
        cmd_part = run_match.group(1).lstrip()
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
        if base_id not in self._allowed and not SPDX_IDENTIFIER_RE.match(base_id):
            raise _SpdxParseError
        if self._peek() == "WITH":
            self._consume()
            exc = self._peek()
            if exc is None or exc in {"AND", "OR", "WITH", "(", ")"}:
                raise _SpdxParseError
            exc_id = self._consume()
            if not SPDX_IDENTIFIER_RE.match(exc_id):
                raise _SpdxParseError
            full_id = f"{base_id} WITH {exc_id}"
            return full_id in self._allowed
        return base_id in self._allowed


def is_license_allowed(expr: str, policy: LicensePolicy) -> bool:
    """Return whether a license expression satisfies the compliance policy."""
    normalized = normalize_license_expression(expr, policy.aliases)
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
        return [path for path in completed.stdout.decode("utf-8").split("\0") if path]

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

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            return dict(pool.map(_fetch_one, unique_coords))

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
        violations: list[LicenseViolation] = []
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
            violations.append(LicenseViolation(package=pkg, license_expr=expr, reason=reason))
        return violations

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
        resolved = self.resolve_licenses(packages)
        violations = self.evaluate(packages, resolved, policy)
        if violations:
            for violation in violations:
                logger.error(
                    "%s %s@%s (%s): %s",
                    violation.package.source,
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
    if args.paths_from_stdin:
        stdin_paths = [
            path for path in sys.stdin.buffer.read().decode("utf-8").split("\0") if path
        ]

        def _stdin_path_lister(_root: Path) -> list[str]:
            return stdin_paths

        path_lister = _stdin_path_lister
    try:
        DependencyLicenseChecker(root.resolve(), path_lister=path_lister).check()
    except DependencyLicenseCheckError as error:
        logger.exception("Dependency license check failed")
        return error.exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
