"""Tests for the third-party dependency license compliance check."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from dependency_license_check import (
    ALLOWLIST_NAME,
    DependencyLicenseChecker,
    DependencyLicenseCheckError,
    LicensePolicy,
    PackageRef,
    extract_npm_license,
    extract_pypi_license,
    is_license_allowed,
    main,
    parse_pnpm_lock,
    parse_poetry_lock,
    parse_requirements_txt,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALLOWLIST_PATH = REPOSITORY_ROOT / ALLOWLIST_NAME


def write_fixture(root: Path) -> list[str]:
    """Create a minimal repository fixture with manifests and policy."""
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
        assert not is_license_allowed("AND MIT", policy)
        assert not is_license_allowed("UNKNOWN", policy)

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
                        "license": "Dual License",
                        "classifiers": [
                            "License :: OSI Approved :: Apache Software License",
                            "License :: OSI Approved :: BSD License",
                        ],
                    }
                }
            )
            == "Apache-2.0 AND BSD-3-Clause"
        )
        assert extract_npm_license({"license": "ISC"}) == "ISC"
        assert extract_npm_license({"license": {"type": "MIT"}}) == "MIT"
        assert extract_npm_license({}) == "UNKNOWN"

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

    def test_unrecognized_requirement_logs_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        req = tmp_path / "requirements.txt"
        req.write_text("git+https://example.com/repo.git\n", encoding="utf-8")
        assert parse_requirements_txt(req, tmp_path) == []
        assert "Skipping unrecognized requirement line" in caplog.text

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
