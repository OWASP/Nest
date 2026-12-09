"""Tests for the third-party dependency license compliance check."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from dependency_license_check import (
    ALLOWLIST_NAME,
    DependencyLicenseChecker,
    DependencyLicenseCheckError,
    LicensePolicy,
    PackageRef,
    default_fetch_apk_index,
    default_fetch_json,
    extract_npm_license,
    extract_pypi_license,
    fetch_apk_license,
    is_license_allowed,
    main,
    parse_dockerfile_apk,
    parse_pnpm_lock,
    parse_poetry_lock,
    parse_requirements_txt,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALLOWLIST_PATH = REPOSITORY_ROOT / ALLOWLIST_NAME


def write_fixture(root: Path) -> list[str]:
    """Create a minimal repository fixture with manifests and policy.

    Args:
        root (Path): Temporary directory root for the fixture repository.

    Returns:
        list[str]: Repository-relative paths consumed by the injected path lister.

    """
    (root / ALLOWLIST_NAME).write_text(
        json.dumps(
            {
                "allowed_licenses": ["Apache-2.0", "MIT", "BSD-3-Clause", "MPL-2.0"],
                "aliases": {"MIT License": "MIT"},
                "exceptions": {
                    "pypi:legacy-pkg": {
                        "license": "LGPL-2.1-only",
                        "reason": "Approved fixture exception.",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "backend").mkdir(parents=True)
    (root / "backend" / "poetry.lock").write_text(
        '[[package]]\nname = "requests"\nversion = "2.32.3"\n',
        encoding="utf-8",
    )
    (root / "backend" / "requirements").mkdir(parents=True)
    (root / "backend" / "requirements" / "build.txt").write_text(
        "# comment\npackaging==26.2 \\\n    --hash=sha256:abc\n",
        encoding="utf-8",
    )
    (root / "frontend").mkdir(parents=True)
    (root / "frontend" / "pnpm-lock.yaml").write_text(
        "lockfileVersion: '9.0'\n"
        "packages:\n"
        "  '@scope/pkg@1.2.3(react@19.0.0)':\n"
        "    resolution: {}\n",
        encoding="utf-8",
    )
    return [
        ALLOWLIST_NAME,
        "backend/poetry.lock",
        "backend/requirements/build.txt",
        "frontend/pnpm-lock.yaml",
    ]


class TestDependencyLicenseCheck:
    """Tests for ``DependencyLicenseChecker`` and policy evaluation."""

    def test_repository_allowlist_is_valid(self) -> None:
        policy = LicensePolicy.from_file(ALLOWLIST_PATH)
        assert {"Apache-2.0", "MIT", "BSD-3-Clause", "MPL-2.0"} <= policy.allowed_licenses
        for key, entry in policy.exceptions.items():
            assert ":" in key
            assert key == key.lower()
            assert "license" in entry
            assert "reason" in entry

    def test_manifest_parsers(self, tmp_path: Path) -> None:
        write_fixture(tmp_path)

        poetry_pkgs = parse_poetry_lock(tmp_path / "backend" / "poetry.lock", tmp_path)
        assert poetry_pkgs == [
            PackageRef(
                ecosystem="pypi",
                name="requests",
                version="2.32.3",
                source="backend/poetry.lock",
            )
        ]

        req_pkgs = parse_requirements_txt(
            tmp_path / "backend" / "requirements" / "build.txt", tmp_path
        )
        assert req_pkgs == [
            PackageRef(
                ecosystem="pypi",
                name="packaging",
                version="26.2",
                source="backend/requirements/build.txt",
            )
        ]

        pnpm_pkgs = parse_pnpm_lock(tmp_path / "frontend" / "pnpm-lock.yaml", tmp_path)
        assert pnpm_pkgs == [
            PackageRef(
                ecosystem="npm",
                name="@scope/pkg",
                version="1.2.3",
                source="frontend/pnpm-lock.yaml",
            )
        ]

    def test_spdx_expression_evaluation(self) -> None:
        policy = LicensePolicy(
            allowed_licenses=frozenset({"Apache-2.0", "MIT", "MPL-2.0"}),
            aliases={"MIT License": "MIT"},
            exceptions={},
        )
        assert is_license_allowed("MIT", policy)
        assert is_license_allowed("MIT License", policy)
        assert is_license_allowed("Apache-2.0 OR GPL-3.0-only", policy)
        assert is_license_allowed("MPL-2.0 AND (Apache-2.0 OR MIT)", policy)
        assert is_license_allowed("MIT/Apache-2.0", policy)
        assert not is_license_allowed("GPL-3.0-only", policy)
        assert not is_license_allowed("MIT AND GPL-3.0-only", policy)
        assert not is_license_allowed("MIT WITH LicenseRef-unreviewed", policy)
        assert not is_license_allowed("(MIT", policy)
        assert not is_license_allowed("MIT OR", policy)
        assert not is_license_allowed("MIT OR +", policy)
        assert is_license_allowed("MIT OR GPL-3.0-only", policy)
        assert is_license_allowed("MIT OR SEE LICENSE IN FEEL-FREE.md", policy)
        assert not is_license_allowed("AND MIT", policy)
        assert not is_license_allowed("UNKNOWN", policy)
        assert is_license_allowed("((Apache-2.0 OR MIT) AND MPL-2.0)", policy)
        assert not is_license_allowed("(" * 1000 + "MIT" + ")" * 1000, policy)

        with_policy = LicensePolicy(
            allowed_licenses=frozenset({"Apache-2.0 WITH LLVM-exception"}),
            aliases={},
            exceptions={},
        )
        assert is_license_allowed("Apache-2.0 WITH LLVM-exception", with_policy)
        assert is_license_allowed("Apache-2.0 WITH LLVM-exception OR GPL-3.0-only", with_policy)

    def test_metadata_extractors(self) -> None:
        assert (
            extract_pypi_license({"info": {"license_expression": "MIT", "license": "Other"}})
            == "MIT"
        )
        assert (
            extract_pypi_license(
                {
                    "info": {
                        "license": "Other",
                        "classifiers": ["License :: OSI Approved :: MIT License"],
                    }
                }
            )
            == "MIT"
        )
        assert extract_pypi_license({"info": {"license": "Other"}}) == "UNKNOWN"
        assert (
            extract_pypi_license(
                {
                    "info": {
                        "license": "Dual License",
                        "classifiers": [
                            "License :: OSI Approved :: Apache Software License",
                            "License :: OSI Approved :: BSD License",
                        ],
                    }
                }
            )
            == "UNKNOWN"
        )
        assert (
            extract_pypi_license(
                {
                    "info": {
                        "classifiers": [
                            "License :: OSI Approved :: MIT License",
                            "Programming Language :: Python :: 3",
                        ]
                    }
                }
            )
            == "MIT"
        )
        assert (
            extract_pypi_license(
                {
                    "info": {
                        "classifiers": [
                            "License :: OSI Approved :: MIT License",
                            "License :: OSI Approved :: GNU Affero General Public License v3",
                        ]
                    }
                }
            )
            == "MIT AND UNKNOWN"
        )
        assert (
            extract_pypi_license(
                {
                    "info": {
                        "classifiers": [
                            "License :: OSI Approved :: MIT License",
                            "License :: OSI Approved :: BSD License",
                        ]
                    }
                }
            )
            == "MIT AND UNKNOWN"
        )
        assert extract_npm_license({"license": "ISC"}) == "ISC"
        assert extract_npm_license({"license": {"type": "MIT"}}) == "MIT"
        assert extract_npm_license({}) == "UNKNOWN"
        assert (
            fetch_apk_license(
                "busybox",
                "3.23",
                index_fetcher=lambda _ver: {"busybox": "GPL-2.0-only"},
            )
            == "GPL-2.0-only"
        )
        assert (
            fetch_apk_license(
                "missing-pkg",
                "3.23",
                index_fetcher=lambda _ver: {"busybox": "GPL-2.0-only"},
            )
            == "UNKNOWN"
        )

    def test_poetry_rejects_unsupported_source(self, tmp_path: Path) -> None:
        lockfile = tmp_path / "poetry.lock"
        lockfile.write_text(
            '[[package]]\nname = "requests"\nversion = "2.32.3"\n\n'
            '[package.source]\ntype = "git"\nurl = "https://example.com/requests.git"\n',
            encoding="utf-8",
        )
        with pytest.raises(DependencyLicenseCheckError, match="Unsupported Poetry source 'git'"):
            parse_poetry_lock(lockfile, tmp_path)

    def test_poetry_rejects_invalid_package_table(self, tmp_path: Path) -> None:
        lockfile = tmp_path / "poetry.lock"
        lockfile.write_text('[package]\nname = "requests"\nversion = "2.32.3"\n', encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match="Invalid Poetry package table"):
            parse_poetry_lock(lockfile, tmp_path)

    @pytest.mark.parametrize(
        "line",
        [
            "--index-url https://private.example/simple\n",
            "--index-ur https://private.example/simple\n",
            "--extra-index-ur https://private.example/simple\n",
            "--extra-index-ur=https://private.example/simple\n",
            "--no-inde\n",
            "-e git+https://example.com/pkg.git#egg=pkg\n",
            "-e./local-pkg\n",
            "--editable=./local-pkg\n",
            "-c constraints.txt\n",
            "--constraint=constraints.txt\n",
        ],
    )
    def test_requirements_rejects_unsupported_options(self, tmp_path: Path, line: str) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text(f"{line}requests==2.32.3\n", encoding="utf-8")
        with pytest.raises(
            DependencyLicenseCheckError, match="Unsupported requirements source option"
        ):
            parse_requirements_txt(req, tmp_path)

    def test_requirements_preserves_continuation_and_supported_options(
        self, tmp_path: Path
    ) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text(
            "--require-hashes\n"
            "--only-binary :all:\n"
            "demo==1.2\\\n"
            "3\n"
            "alpha==1.2\\\n"
            "# comment ends continuation\n"
            "--pre\n"
            "packaging==26.2 \\\n"
            "    --hash=sha256:abc\n",
            encoding="utf-8",
        )
        assert parse_requirements_txt(req, tmp_path) == [
            PackageRef(ecosystem="pypi", name="demo", version="1.23", source="requirements.txt"),
            PackageRef(ecosystem="pypi", name="alpha", version="1.2", source="requirements.txt"),
            PackageRef(
                ecosystem="pypi", name="packaging", version="26.2", source="requirements.txt"
            ),
        ]

    def test_exception_rejects_duplicate_canonical_keys_and_blank_version(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["MIT"],
                    "exceptions": {
                        "pypi:Legacy_Pkg": {"license": "LGPL-2.1-only", "reason": "First."},
                        "pypi:legacy-pkg": {"license": "GPL-3.0-only", "reason": "Conflict."},
                    },
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(DependencyLicenseCheckError, match="duplicate exception key"):
            LicensePolicy.from_file(tmp_path / ALLOWLIST_NAME)

        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["MIT"],
                    "exceptions": {
                        "npm:apexcharts": {
                            "version": "   ",
                            "license": "SEE LICENSE IN LICENSE.md",
                            "reason": "Blank version.",
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(DependencyLicenseCheckError, match="nonblank 'version'"):
            LicensePolicy.from_file(tmp_path / ALLOWLIST_NAME)

    def test_exception_requires_nonblank_reason(self, tmp_path: Path) -> None:
        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["MIT"],
                    "exceptions": {"pypi:pgvector": {"license": "UNKNOWN", "reason": "  "}},
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(DependencyLicenseCheckError, match="nonblank 'reason'"):
            LicensePolicy.from_file(tmp_path / ALLOWLIST_NAME)

    def test_default_fetch_json_rejects_non_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake_response = type("FakeResponse", (), {"status": 200, "read": lambda _self: b"[]"})()
        fake_conn = type(
            "FakeConn",
            (),
            {
                "request": lambda *_args, **_kwargs: None,
                "getresponse": lambda _self: fake_response,
            },
        )()
        monkeypatch.setattr("dependency_license_check._get_https_connection", lambda _h: fake_conn)
        with pytest.raises(DependencyLicenseCheckError, match="must be a JSON object"):
            default_fetch_json("https://pypi.org/pypi/requests/2.32.3/json")

    def test_default_fetch_apk_index_handles_missing_member(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz"):
            pass
        payload = buf.getvalue()
        fake_response = type("FakeResponse", (), {"status": 200, "read": lambda _self: payload})()
        fake_conn = type(
            "FakeConn",
            (),
            {
                "request": lambda *_args, **_kwargs: None,
                "getresponse": lambda _self: fake_response,
            },
        )()
        monkeypatch.setattr("dependency_license_check._get_https_connection", lambda _h: fake_conn)
        with pytest.raises(DependencyLicenseCheckError, match="Missing APKINDEX entry"):
            default_fetch_apk_index("3.99-test")

    def test_default_fetch_apk_index_handles_truncated_gzip(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as archive:
            data = b"P:busybox\nV:1.37.0-r31\nL:GPL-2.0-only\n\n"
            info = tarfile.TarInfo("APKINDEX")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        truncated = buf.getvalue()[: len(buf.getvalue()) // 2]
        fake_response = type(
            "FakeResponse", (), {"status": 200, "read": lambda _self: truncated}
        )()
        fake_conn = type(
            "FakeConn",
            (),
            {
                "request": lambda *_args, **_kwargs: None,
                "getresponse": lambda _self: fake_response,
            },
        )()
        monkeypatch.setattr("dependency_license_check._get_https_connection", lambda _h: fake_conn)
        with pytest.raises(DependencyLicenseCheckError, match="Failed to fetch Alpine APKINDEX"):
            default_fetch_apk_index("3.98-truncated")

    def test_default_fetch_json_rejects_invalid_utf8(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake_response = type(
            "FakeResponse", (), {"status": 200, "read": lambda _self: b"\xff\xfe"}
        )()
        fake_conn = type(
            "FakeConn",
            (),
            {
                "request": lambda *_args, **_kwargs: None,
                "getresponse": lambda _self: fake_response,
            },
        )()
        monkeypatch.setattr("dependency_license_check._get_https_connection", lambda _h: fake_conn)
        with pytest.raises(DependencyLicenseCheckError, match="Failed to fetch registry metadata"):
            default_fetch_json("https://pypi.org/pypi/requests/2.32.3/json")

    def test_fetch_apk_license_passes_target_arch(self) -> None:
        recorded: list[tuple[str, str]] = []

        def fake_index(alpine_ver: str, arch: str) -> dict[str, tuple[str, str]]:
            recorded.append((alpine_ver, arch))
            return {"busybox": ("1.37.0-r31", "GPL-2.0-only")}

        assert (
            fetch_apk_license(
                "busybox",
                "3.23:aarch64:>=1.37.0-r31",
                index_fetcher=fake_index,
            )
            == "GPL-2.0-only"
        )
        assert (
            fetch_apk_license("busybox", "3.23:aarch64:~1.37", index_fetcher=fake_index)
            == "GPL-2.0-only"
        )
        assert (
            fetch_apk_license("busybox", "3.23:aarch64:<~1.37", index_fetcher=fake_index)
            == "GPL-2.0-only"
        )
        assert (
            fetch_apk_license("busybox", "3.23:aarch64:>~1.37", index_fetcher=fake_index)
            == "GPL-2.0-only"
        )
        assert recorded == [("3.23", "aarch64")] * 4
        for bad_constraint in ["=1.36.0-r0", "~1.3", ">~1.38.0-r0", "<~1.36"]:
            with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
                fetch_apk_license(
                    "busybox",
                    f"3.23:aarch64:{bad_constraint}",
                    index_fetcher=fake_index,
                )

        assert (
            fetch_apk_license(
                "busybox",
                "3.23",
                index_fetcher=lambda _ver: {"busybox": ("1.37.0-r31", "GPL-2.0-only")},
            )
            == "GPL-2.0-only"
        )
        assert (
            fetch_apk_license(
                "busybox",
                "3.23:aarch64",
                index_fetcher=lambda _ver, _arch: {"busybox": ("1.37.0-r31", "GPL-2.0-only")},
            )
            == "GPL-2.0-only"
        )

    def test_apk_prerelease_version_ordering(self) -> None:
        def rc_index(_ver: str, _arch: str) -> dict[str, tuple[str, str]]:
            return {"demo": ("1.2_rc1-r0", "MIT")}

        with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
            fetch_apk_license("demo", "3.23:x86_64:>=1.2-r0", index_fetcher=rc_index)

        assert (
            fetch_apk_license("demo", "3.23:x86_64:>=1.2_pre1-r0", index_fetcher=rc_index) == "MIT"
        )

        def final_index(_ver: str, _arch: str) -> dict[str, tuple[str, str]]:
            return {"demo": ("1.2-r0", "MIT")}

        assert (
            fetch_apk_license("demo", "3.23:x86_64:>=1.2-r0", index_fetcher=final_index) == "MIT"
        )
        assert (
            fetch_apk_license("demo", "3.23:x86_64:>=1.2_rc1-r0", index_fetcher=final_index)
            == "MIT"
        )
        with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
            fetch_apk_license("demo", "3.23:x86_64:>=1.2_p1-r0", index_fetcher=final_index)
        with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
            fetch_apk_license(
                "demo",
                "3.23:x86_64:>=1.2-r0",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.02-r0", "MIT")},
            )
        assert (
            fetch_apk_license(
                "demo",
                "3.23:x86_64:>=1.2-r0",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.10-r0", "MIT")},
            )
            == "MIT"
        )

    def test_apk_fuzzy_version_token_boundaries(self) -> None:
        assert (
            fetch_apk_license(
                "demo",
                "3.23:x86_64:~1.2",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.2_rc1-r0", "MIT")},
            )
            == "MIT"
        )
        assert (
            fetch_apk_license(
                "demo",
                "3.23:x86_64:~1.2",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.2.1-r0", "MIT")},
            )
            == "MIT"
        )
        with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
            fetch_apk_license(
                "demo",
                "3.23:x86_64:~1.2",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.20-r0", "MIT")},
            )
        with pytest.raises(DependencyLicenseCheckError, match="does not satisfy"):
            fetch_apk_license(
                "demo",
                "3.23:x86_64:~1.2",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.02-r0", "MIT")},
            )
        assert (
            fetch_apk_license(
                "demo",
                "3.23:x86_64:~1.02",
                index_fetcher=lambda _ver, _arch: {"demo": ("1.02-r0", "MIT")},
            )
            == "MIT"
        )

    def test_apk_index_failure_shared_within_scan_and_retried_across_scans(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []
        fail_community = True

        def _make_apkindex(pkg_name: str) -> bytes:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as archive:
                data = f"P:{pkg_name}\nV:1.0.0-r0\nL:MIT\n\n".encode()
                info = tarfile.TarInfo("APKINDEX")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
            return buf.getvalue()

        def fake_fetch_text(url: str) -> str:
            calls.append(url)
            if "/community/" in url and fail_community:
                message = "community timeout"
                raise DependencyLicenseCheckError(message)
            pkg = "git" if "/main/" in url else "curl"
            with tarfile.open(fileobj=io.BytesIO(_make_apkindex(pkg)), mode="r:gz") as archive:
                member = archive.extractfile("APKINDEX")
                assert member is not None
                return member.read().decode("utf-8")

        monkeypatch.setattr("dependency_license_check._fetch_apk_index_text", fake_fetch_text)
        monkeypatch.setattr("dependency_license_check._APK_INDEX_CACHE", {})
        checker = DependencyLicenseChecker(tmp_path, max_workers=4)
        packages = [
            PackageRef(
                ecosystem="apk", name="git", version="3.97-shared:x86_64", source="Dockerfile"
            ),
            PackageRef(
                ecosystem="apk", name="curl", version="3.97-shared:x86_64", source="Dockerfile"
            ),
            PackageRef(
                ecosystem="apk", name="bash", version="3.97-shared:x86_64", source="Dockerfile"
            ),
        ]

        first = checker.resolve_licenses(packages)
        assert all(value == "FETCH_FAILED" for value in first.values())
        assert len(calls) == 2

        fail_community = False
        second = checker.resolve_licenses(packages)
        assert second == {
            ("apk", "git", "3.97-shared:x86_64"): "MIT",
            ("apk", "curl", "3.97-shared:x86_64"): "MIT",
            ("apk", "bash", "3.97-shared:x86_64"): "UNKNOWN",
        }
        assert len(calls) == 4

    @pytest.mark.parametrize(
        ("content", "match"),
        [
            ("lockfileVersion: '9.0'\npackages:\n  '@1.2.3': {}\n", "malformed package key"),
            ("lockfileVersion: '9.0'\npackages:\n  123: {}\n", "non-string package key"),
            (
                "lockfileVersion: '9.0'\npackages:\n  'yolkbot@https://yolkbot.xyz': {}\n",
                "Unsupported non-registry pnpm package",
            ),
            (
                (
                    "lockfileVersion: '9.0'\npackages:\n  'example@1.0.0':\n"
                    "    resolution:\n      integrity: sha512-abc\n"
                    "      tarball: https://downloads.example.net/example-1.0.0.tgz\n"
                ),
                "Unsupported non-registry pnpm package",
            ),
        ],
    )
    def test_invalid_or_url_pnpm_keys_fail_closed(
        self, tmp_path: Path, content: str, match: str
    ) -> None:
        lockfile = tmp_path / "pnpm-lock.yaml"
        lockfile.write_text(content, encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match=match):
            parse_pnpm_lock(lockfile, tmp_path)

    def test_parse_dockerfile_apk(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("dependency_license_check._default_apk_arch", lambda: "x86_64")
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(
            "FROM --platform=linux/arm64 python:3.13.18-alpine3.23 AS base\n"
            "FROM base AS runtime\n"
            "RUN echo 'apk add fake-pkg'\n"
            "RUN [ -f /etc/alpine-release ] && apk add --no-cache curl\n"
            "RUN --mount=type=cache,target=/var/cache/apk \\\n"
            "    apk --no-cache update && \\\n"
            "    apk --no-cache add --virtual build-tools \\\n"
            '        "busybox>=1.37.0-r31" \\\n'
            "        # inline comment\n"
            '        "postgresql16-client>=16.16-r0" # trailing comment\n'
            'RUN ["apk", "add", "--no-cache", "-t", "runtime-deps", "git"]\n',
            encoding="utf-8",
        )
        assert parse_dockerfile_apk(dockerfile, tmp_path) == [
            PackageRef(ecosystem="apk", name="curl", version="3.23:aarch64", source="Dockerfile"),
            PackageRef(
                ecosystem="apk",
                name="busybox",
                version="3.23:aarch64:>=1.37.0-r31",
                source="Dockerfile",
            ),
            PackageRef(
                ecosystem="apk",
                name="postgresql16-client",
                version="3.23:aarch64:>=16.16-r0",
                source="Dockerfile",
            ),
            PackageRef(ecosystem="apk", name="git", version="3.23:aarch64", source="Dockerfile"),
        ]

    @pytest.mark.parametrize(
        "run_line",
        [
            "RUN apk --repository https://dl-cdn.alpinelinux.org/alpine/edge/testing add git\n",
            "RUN apk add --repository https://dl-cdn.alpinelinux.org/alpine/edge/testing git\n",
            "RUN apk add -Xhttps://dl-cdn.alpinelinux.org/alpine/edge/testing git\n",
            "RUN apk add -X https://dl-cdn.alpinelinux.org/alpine/edge/testing git\n",
        ],
    )
    def test_parse_dockerfile_apk_rejects_repository_override(
        self, tmp_path: Path, run_line: str
    ) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(f"FROM alpine:3.23\n{run_line}", encoding="utf-8")
        with pytest.raises(
            DependencyLicenseCheckError, match="Unsupported apk repository override"
        ):
            parse_dockerfile_apk(dockerfile, tmp_path)

    def test_parse_dockerfile_apk_resolves_build_args_and_arch_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("dependency_license_check._default_apk_arch", lambda: "x86_64")
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(
            "ARG ALPINE_VERSION=3.23\n"
            "FROM alpine:${ALPINE_VERSION} AS base\n"
            "RUN apk --arch aarch64 --root /target add git\n"
            "RUN apk add --arch=armhf curl\n"
            "RUN apk add --no-cache bash\n",
            encoding="utf-8",
        )
        assert parse_dockerfile_apk(dockerfile, tmp_path) == [
            PackageRef(ecosystem="apk", name="git", version="3.23:aarch64", source="Dockerfile"),
            PackageRef(ecosystem="apk", name="curl", version="3.23:armhf", source="Dockerfile"),
            PackageRef(ecosystem="apk", name="bash", version="3.23:x86_64", source="Dockerfile"),
        ]

    def test_parse_dockerfile_apk_handles_or_operators_and_quoted_separator(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("dependency_license_check._default_apk_arch", lambda: "x86_64")
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(
            "FROM alpine:3.23\n"
            "RUN false||apk add curl\n"
            "RUN false || apk add bash\n"
            "RUN echo ok;# note || apk add nonexistent-review-package\n"
            'RUN echo "||" && echo "ok;#not-comment" && apk add --virtual .build-deps git\n'
            'RUN cmd "||" apk add ignored-after-quoted-or\n',
            encoding="utf-8",
        )
        assert parse_dockerfile_apk(dockerfile, tmp_path) == [
            PackageRef(ecosystem="apk", name="curl", version="3.23:x86_64", source="Dockerfile"),
            PackageRef(ecosystem="apk", name="bash", version="3.23:x86_64", source="Dockerfile"),
            PackageRef(ecosystem="apk", name="git", version="3.23:x86_64", source="Dockerfile"),
        ]

    def test_parse_dockerfile_apk_rejects_local_apk_files(self, tmp_path: Path) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(
            "FROM alpine:3.23\nRUN apk add ./demo-1.0-r0.apk\n", encoding="utf-8"
        )
        with pytest.raises(DependencyLicenseCheckError, match="Unsupported local apk package"):
            parse_dockerfile_apk(dockerfile, tmp_path)

    @pytest.mark.parametrize(
        ("content", "match"),
        [
            (
                "ARG ALPINE_VERSION\nFROM alpine:${ALPINE_VERSION}\nRUN apk add git\n",
                "Unresolvable Alpine release",
            ),
            (
                "FROM alpine:latest\nRUN apk add git\n",
                "Unresolvable Alpine release",
            ),
            (
                "ARG BASE_IMAGE\nFROM ${BASE_IMAGE}\nRUN apk add git\n",
                "Cannot resolve Alpine release",
            ),
            (
                "FROM alpine:3.23\nRUN apk add --arch\n",
                "Missing value for apk --arch",
            ),
            (
                "FROM alpine:3.23\nRUN apk --arch= add git\n",
                "Missing value for apk --arch",
            ),
            (
                "FROM alpine:3.23\nRUN apk --arch --no-cache add git\n",
                "Missing value for apk --arch",
            ),
        ],
    )
    def test_parse_dockerfile_apk_rejects_unresolvable_release_or_invalid_arch(
        self, tmp_path: Path, content: str, match: str
    ) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(content, encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match=match):
            parse_dockerfile_apk(dockerfile, tmp_path)

    def test_list_repository_paths_uses_git(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        recorded: dict[str, object] = {}

        def fake_run(args: Sequence[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            recorded["args"] = tuple(args)
            recorded["cwd"] = kwargs.get("cwd")
            return subprocess.CompletedProcess(
                args=list(args),
                returncode=0,
                stdout=b"backend/poetry.lock\0",
                stderr=b"",
            )

        monkeypatch.setattr("dependency_license_check.subprocess.run", fake_run)
        assert DependencyLicenseChecker(tmp_path).list_repository_paths() == [
            "backend/poetry.lock"
        ]
        assert recorded["cwd"] == tmp_path
        assert "--others" in recorded["args"]
        assert "--cached" in recorded["args"]
        assert "--exclude-standard" in recorded["args"]

    def test_check_passes_with_allowed_and_exception(self, tmp_path: Path) -> None:
        paths = write_fixture(tmp_path)
        (tmp_path / "backend" / "poetry.lock").write_text(
            '[[package]]\nname = "requests"\nversion = "2.32.3"\n'
            '[[package]]\nname = "Legacy_Pkg"\nversion = "1.0.0"\n',
            encoding="utf-8",
        )
        licenses = {
            ("pypi", "requests", "2.32.3"): "Apache-2.0",
            ("pypi", "Legacy_Pkg", "1.0.0"): "LGPL-2.1-only",
            ("pypi", "packaging", "26.2"): "BSD-3-Clause",
            ("npm", "@scope/pkg", "1.2.3"): "MIT",
        }
        checker = DependencyLicenseChecker(
            tmp_path,
            fetcher=lambda eco, name, ver: licenses[(eco, name, ver)],
            path_lister=lambda _: paths,
        )
        checker.check()

    def test_check_fails_on_disallowed_license(self, tmp_path: Path) -> None:
        paths = write_fixture(tmp_path)
        licenses = {
            ("pypi", "requests", "2.32.3"): "GPL-3.0-only",
            ("pypi", "packaging", "26.2"): "BSD-3-Clause",
            ("npm", "@scope/pkg", "1.2.3"): "MIT",
        }
        checker = DependencyLicenseChecker(
            tmp_path,
            fetcher=lambda eco, name, ver: licenses[(eco, name, ver)],
            path_lister=lambda _: paths,
        )
        with pytest.raises(DependencyLicenseCheckError, match="1 violation"):
            checker.check()

    def test_check_reports_excessive_spdx_nesting_without_recursion_error(
        self, tmp_path: Path
    ) -> None:
        paths = write_fixture(tmp_path)
        licenses = {
            ("pypi", "requests", "2.32.3"): "(" * 1500 + "MIT" + ")" * 1500,
            ("pypi", "packaging", "26.2"): "GPL-3.0-only",
            ("npm", "@scope/pkg", "1.2.3"): "MIT",
        }
        checker = DependencyLicenseChecker(
            tmp_path,
            fetcher=lambda eco, name, ver: licenses[(eco, name, ver)],
            path_lister=lambda _: paths,
        )
        with pytest.raises(DependencyLicenseCheckError, match="2 violation"):
            checker.check()

    def test_version_pinned_exception_rejects_unreviewed_release(self, tmp_path: Path) -> None:
        paths = write_fixture(tmp_path)
        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["Apache-2.0", "BSD-3-Clause"],
                    "exceptions": {
                        "npm:@scope/pkg": {
                            "version": "1.2.3",
                            "license": "SEE LICENSE IN LICENSE.md",
                            "reason": "Reviewed pinned release.",
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        licenses = {
            ("pypi", "requests", "2.32.3"): "Apache-2.0",
            ("pypi", "packaging", "26.2"): "BSD-3-Clause",
            ("npm", "@scope/pkg", "1.2.3"): "SEE LICENSE IN LICENSE.md",
        }
        DependencyLicenseChecker(
            tmp_path,
            fetcher=lambda eco, name, ver: licenses[(eco, name, ver)],
            path_lister=lambda _: paths,
        ).check()

        (tmp_path / "frontend" / "pnpm-lock.yaml").write_text(
            "lockfileVersion: '9.0'\npackages:\n  '@scope/pkg@1.2.4':\n    resolution: {}\n",
            encoding="utf-8",
        )
        bumped_licenses = {
            ("pypi", "requests", "2.32.3"): "Apache-2.0",
            ("pypi", "packaging", "26.2"): "BSD-3-Clause",
            ("npm", "@scope/pkg", "1.2.4"): "SEE LICENSE IN LICENSE.md",
        }
        checker = DependencyLicenseChecker(
            tmp_path,
            fetcher=lambda eco, name, ver: bumped_licenses[(eco, name, ver)],
            path_lister=lambda _: paths,
        )
        with pytest.raises(DependencyLicenseCheckError, match="1 violation"):
            checker.check()

    def test_exception_requires_license_key(self, tmp_path: Path) -> None:
        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["MIT"],
                    "exceptions": {"pypi:pgvector": {"reason": "Missing license key"}},
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(DependencyLicenseCheckError, match="must specify a 'license'"):
            LicensePolicy.from_file(tmp_path / ALLOWLIST_NAME)

    def test_non_object_policy_raises_controlled_error(self, tmp_path: Path) -> None:
        (tmp_path / ALLOWLIST_NAME).write_text("[]", encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match="must be a JSON object"):
            LicensePolicy.from_file(tmp_path / ALLOWLIST_NAME)

    @pytest.mark.parametrize(
        "content",
        [
            "lockfileVersion: '9.0'\n",
            "lockfileVersion: '9.0'\npackages: []\n",
            "- invalid\n",
        ],
    )
    def test_malformed_pnpm_lock_fails_closed(self, tmp_path: Path, content: str) -> None:
        lockfile = tmp_path / "pnpm-lock.yaml"
        lockfile.write_text(content, encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match="Invalid pnpm lockfile"):
            parse_pnpm_lock(lockfile, tmp_path)

    def test_fetch_failure_does_not_match_unknown_exception(self, tmp_path: Path) -> None:
        paths = write_fixture(tmp_path)
        (tmp_path / ALLOWLIST_NAME).write_text(
            json.dumps(
                {
                    "allowed_licenses": ["MIT", "BSD-3-Clause"],
                    "exceptions": {
                        "pypi:requests": {"license": "UNKNOWN", "reason": "No metadata"}
                    },
                }
            ),
            encoding="utf-8",
        )

        def failing_fetcher(_eco: str, name: str, _ver: str) -> str:
            if name == "requests":
                message = "network timeout"
                raise DependencyLicenseCheckError(message)
            return {"packaging": "BSD-3-Clause", "@scope/pkg": "MIT"}[name]

        checker = DependencyLicenseChecker(
            tmp_path,
            fetcher=failing_fetcher,
            path_lister=lambda _: paths,
        )
        with pytest.raises(DependencyLicenseCheckError, match="1 violation"):
            checker.check()

    @pytest.mark.parametrize("directive", ["-r\n", "--requirement=\n", '-r "unclosed\n'])
    def test_malformed_requirement_include_raises_error(
        self, tmp_path: Path, directive: str
    ) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text(directive, encoding="utf-8")
        with pytest.raises(
            DependencyLicenseCheckError, match="Malformed requirements include directive"
        ):
            parse_requirements_txt(req, tmp_path)

    def test_trailing_backslash_requirement_raises_controlled_error(self, tmp_path: Path) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text("requests==2.32.3\n\\\n", encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match="Unsupported requirement entry"):
            parse_requirements_txt(req, tmp_path)

    def test_unrecognized_requirement_raises_error(self, tmp_path: Path) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text("git+https://example.com/repo.git\n", encoding="utf-8")
        with pytest.raises(DependencyLicenseCheckError, match="Unsupported requirement entry"):
            parse_requirements_txt(req, tmp_path)

    def test_requirements_include_and_cycle_prevention(self, tmp_path: Path) -> None:
        req_dir = tmp_path / "requirements"
        pins_dir = req_dir / "pins"
        pins_dir.mkdir(parents=True)
        main_req = req_dir / "base.txt"
        runtime_req = pins_dir / "runtime.txt"
        hash_req = pins_dir / "runtime.txt#legacy"
        main_req.write_text(
            '-r "pins/runtime.txt" # inline comment\n'
            "-r pins/runtime.txt#legacy\n"
            "packaging==26.2\n",
            encoding="utf-8",
        )
        runtime_req.write_text(
            '--requirement="../base.txt"\nrequests==2.32.3\n',
            encoding="utf-8",
        )
        hash_req.write_text("urllib3==2.3.0\n", encoding="utf-8")
        parsed = parse_requirements_txt(main_req, tmp_path)
        assert parsed == [
            PackageRef(
                ecosystem="pypi",
                name="requests",
                version="2.32.3",
                source="requirements/pins/runtime.txt",
            ),
            PackageRef(
                ecosystem="pypi",
                name="urllib3",
                version="2.3.0",
                source="requirements/pins/runtime.txt#legacy",
            ),
            PackageRef(
                ecosystem="pypi",
                name="packaging",
                version="26.2",
                source="requirements/base.txt",
            ),
        ]

    def test_main_returns_nonzero_on_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        write_fixture(tmp_path)

        def fail_check(_self: DependencyLicenseChecker) -> None:
            message = "failed"
            raise DependencyLicenseCheckError(message, exit_code=1)

        monkeypatch.setattr(DependencyLicenseChecker, "check", fail_check)
        assert main(["--repository-root", str(tmp_path)]) == 1

    def test_main_paths_from_stdin(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        paths = write_fixture(tmp_path)
        fake_stdin = type("FakeStdin", (), {"buffer": io.BytesIO("\0".join(paths).encode())})()
        monkeypatch.setattr(sys, "stdin", fake_stdin)

        def fake_fetch(_eco: str, name: str, _ver: str) -> str:
            return {"requests": "Apache-2.0", "packaging": "BSD-3-Clause", "@scope/pkg": "MIT"}[
                name
            ]

        monkeypatch.setattr("dependency_license_check.fetch_package_license", fake_fetch)
        assert main(["--repository-root", str(tmp_path), "--paths-from-stdin"]) == 0
