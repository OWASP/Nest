"""Third-party dependency license compliance check."""

from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import json
import logging
import re
import shlex
import subprocess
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
HTTP_OK = 200
HTTP_NOT_FOUND = 404
FETCH_FAILED = "FETCH_FAILED"
AMBIGUOUS_INLINE_LICENSES = frozenset(
    {"UNKNOWN", "DUAL LICENSE", "DUAL-LICENSE", "OTHER/PROPRIETARY LICENSE"}
)

PYPI_URL_TEMPLATE = "https://pypi.org/pypi/{name}/{version}/json"
NPM_URL_TEMPLATE = "https://registry.npmjs.org/{name}/{version}"
USER_AGENT = "owasp-nest-dependency-license-check/1.0"
_THREAD_LOCAL = threading.local()

CLASSIFIER_TO_SPDX: dict[str, str] = {
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: Artistic License": "Artistic-2.0",
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: GNU General Public License (GPL)": "GPL-2.0-only",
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
    "License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)": (
        "LGPL-2.1-only"
    ),
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: Zope Public License": "ZPL-2.1",
    "License :: Public Domain": "CC0-1.0",
}

REQUIREMENT_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*==\s*([^\s;#\\]+)")
SPDX_TOKEN_RE = re.compile(r"\(|\)|[^\s()]+")


class DependencyLicenseCheckError(Exception):
    """Raised when dependency license compliance check fails."""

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


def _parse_exceptions(raw_exceptions: object, path: Path) -> dict[str, dict[str, str]]:
    """Validate and normalize package-level policy exceptions."""
    if not isinstance(raw_exceptions, dict):
        message = f"Policy {path} 'exceptions' must be a mapping"
        raise DependencyLicenseCheckError(message)

    normalized_exceptions: dict[str, dict[str, str]] = {}
    for raw_key, entry in raw_exceptions.items():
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
        ecosystem, pkg_name = raw_key.split(":", 1)
        normalized_exceptions[_canonical_package_key(ecosystem.lower(), pkg_name)] = entry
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
        return json.loads(body.decode("utf-8"))
    except (http.client.HTTPException, OSError, json.JSONDecodeError) as error:
        message = f"Failed to fetch registry metadata from {url}: {error}"
        raise DependencyLicenseCheckError(message) from error


def _extract_classifier_licenses(info: dict[str, object]) -> list[str]:
    """Extract unique mapped SPDX identifiers from PyPI classifiers."""
    classifiers = info.get("classifiers")
    if not isinstance(classifiers, list):
        return []
    mapped_licenses: list[str] = []
    for classifier in classifiers:
        mapped = CLASSIFIER_TO_SPDX.get(classifier) if isinstance(classifier, str) else None
        if mapped and mapped not in mapped_licenses:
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


def fetch_package_license(
    ecosystem: str,
    name: str,
    version: str,
    *,
    json_fetcher: Callable[[str], dict[str, object]] = default_fetch_json,
) -> str:
    """Resolve the declared license expression for a package from its registry.

    Args:
        ecosystem (str): Package ecosystem (``pypi`` or ``npm``).
        name (str): Package name.
        version (str): Exact pinned package version.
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
        DependencyLicenseCheckError: If the TOML file cannot be parsed.

    """
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    relative = path.relative_to(root).as_posix()
    return [
        PackageRef(
            ecosystem="pypi",
            name=str(pkg["name"]),
            version=str(pkg["version"]),
            source=relative,
        )
        for pkg in data.get("package", [])
        if isinstance(pkg, dict) and "name" in pkg and "version" in pkg
    ]


def _join_requirement_lines(raw_lines: Sequence[str]) -> list[str]:
    """Join backslash-continued requirement lines while stripping blank and comment lines."""
    joined_lines: list[str] = []
    buffer = ""
    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            buffer += stripped[:-1].strip() + " "
            continue
        buffer += stripped
        joined_lines.append(buffer)
        buffer = ""
    if buffer:
        joined_lines.append(buffer)
    return joined_lines


def _extract_requirement_include_target(entry: str) -> str | None:
    """Return the included file target for ``-r`` / ``--requirement`` directives."""
    if not entry.startswith(("-r", "--requirement")):
        return None
    cleaned = re.sub(r"(?:^|\s)#.*$", "", entry).strip()
    try:
        tokens = shlex.split(cleaned)
    except ValueError as error:
        message = f"Malformed requirements include {entry!r}: {error}"
        raise DependencyLicenseCheckError(message) from error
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
    target = _extract_requirement_include_target(entry)
    if target is None:
        return None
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

    Returns:
        list[PackageRef]: Parsed PyPI package references.

    Raises:
        DependencyLicenseCheckError: If an included requirements file is missing or invalid.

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
            logger.warning("Skipping unrecognized requirement line in %s: %s", relative, sanitized)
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


def parse_pnpm_lock(path: Path, root: Path) -> list[PackageRef]:
    """Parse pinned packages from a ``pnpm-lock.yaml`` file.

    Args:
        path (Path): Absolute path to ``pnpm-lock.yaml``.
        root (Path): Repository root for relative source reporting.

    Returns:
        list[PackageRef]: Parsed npm package references.

    Raises:
        DependencyLicenseCheckError: If the YAML file cannot be parsed.

    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as error:
        message = f"Failed to parse {path}: {error}"
        raise DependencyLicenseCheckError(message) from error

    relative = path.relative_to(root).as_posix()
    packages = data.get("packages", {})
    if not isinstance(packages, dict):
        return []

    seen: set[tuple[str, str]] = set()
    refs: list[PackageRef] = []
    for key in packages:
        if not isinstance(key, str):
            continue
        parsed = _split_pnpm_package_key(key)
        if parsed is None or parsed in seen:
            continue
        seen.add(parsed)
        name, version = parsed
        refs.append(PackageRef(ecosystem="npm", name=name, version=version, source=relative))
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
    """Raised when an SPDX license expression is syntactically invalid."""


class _SpdxParser:
    """Recursive-descent parser and evaluator for SPDX license expressions."""

    def __init__(
        self,
        tokens: list[str],
        allowed: frozenset[str],
        aliases: dict[str, str],
    ) -> None:
        """Initialize the SPDX parser."""
        self._tokens = tokens
        self._allowed = allowed
        self._aliases = aliases
        self._pos = 0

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
            self._consume()
            inner = self._parse_or()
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
        if self._peek() == "WITH":
            self._consume()
            exc = self._peek()
            if exc is None or exc in {"AND", "OR", "WITH", "(", ")"}:
                raise _SpdxParseError
            full_id = f"{base_id} WITH {self._consume()}"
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
    """Audit third-party dependency lockfiles against a license allowlist policy."""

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

        def _fetch_one(coord: tuple[str, str, str]) -> tuple[tuple[str, str, str], str]:
            ecosystem, name, version = coord
            try:
                lic = self._fetcher(ecosystem, name, version)
            except DependencyLicenseCheckError as error:
                logger.warning("Could not resolve %s:%s@%s: %s", ecosystem, name, version, error)
                lic = FETCH_FAILED
            return coord, lic

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            return dict(pool.map(_fetch_one, unique_coords))

    @staticmethod
    def _is_package_exempted(pkg: PackageRef, expr: str, policy: LicensePolicy) -> bool:
        """Return whether a package is covered by an explicit policy exception."""
        exception = policy.exceptions.get(pkg.key)
        if exception is None:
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
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    root = args.repository_root if args.repository_root is not None else Path.cwd()
    try:
        DependencyLicenseChecker(root.resolve()).check()
    except DependencyLicenseCheckError as error:
        logger.exception("Dependency license check failed")
        return error.exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
