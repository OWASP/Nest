"""Exercise fixture selection through the fuzz Make target with a Docker stub."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """Create a minimal workspace that includes the production Make targets."""
    (tmp_path / "backend/data").mkdir(parents=True)
    (tmp_path / "backend/make").symlink_to(ROOT / "backend/make", target_is_directory=True)
    (tmp_path / "Makefile").write_text(
        "SHELL := bash\n"
        ".ONESHELL:\n"
        ".SHELLFLAGS := -eu -o pipefail -c\n"
        "include backend/make/data.mk backend/make/test.mk\n"
    )
    docker = tmp_path / "docker"
    docker.write_text(
        "#!/bin/bash\n"
        'case " $* " in\n'
        '  *" run "*" fixture-fetch "*)\n'
        '    printf "%s\\n" "$*" > fetch.args\n'
        '    if [[ -f fail-fetch ]]; then echo "fixture fetch failed" >&2; exit 1; fi\n'
        '    if [[ -n "${NEST_DUMP_SIGNING_IDENTITY:-}" ]]; then\n'
        '      printf "verified fixture"\n'
        "    else\n"
        '      printf "downloaded fixture"\n'
        "    fi ;;\n"
        '  *" up "*" data-loader "*)\n'
        '    fixture="${NEST_RESTORE_FIXTURE:-backend/data/nest.dump}"\n'
        '    printf "%s\\n" "$fixture" > loader.path\n'
        '    cat "$fixture" > restored.dump ;;\n'
        "esac\n"
    )
    docker.chmod(0o755)
    return tmp_path


@pytest.mark.parametrize(
    ("existing", "identity", "expected"),
    [
        (False, "", "downloaded fixture"),
        (True, "", "custom fixture"),
        (True, "trusted signer", "verified fixture"),
    ],
)
def test_fuzz_loads_fixture_without_overwriting_local_dump(
    workspace: Path, existing: bool, identity: str, expected: str
) -> None:
    dump = workspace / "backend/data/nest.dump"
    if existing:
        dump.write_text("custom fixture")

    result = run_fuzz_target(workspace, identity)

    assert result.returncode == 0, result.stderr
    assert (workspace / "restored.dump").read_text() == expected
    if existing:
        assert dump.read_text() == "custom fixture"
    else:
        assert not dump.exists()
    fetch_args = workspace / "fetch.args"
    if identity or not existing:
        assert {"--stdout", "--fresh"} <= set(fetch_args.read_text().split())
        assert not Path((workspace / "loader.path").read_text().strip()).exists()
    else:
        assert not fetch_args.exists()


def test_fuzz_stops_before_loading_if_unsigned_download_fails(workspace: Path) -> None:
    (workspace / "fail-fetch").touch()

    result = run_fuzz_target(workspace, identity="")

    assert result.returncode != 0
    assert "fixture fetch failed" in result.stderr
    assert not (workspace / "loader.path").exists()


def run_fuzz_target(workspace: Path, identity: str) -> subprocess.CompletedProcess[str]:
    """Run the normal Make entry point against the local Docker stub."""
    return subprocess.run(
        ["make", "test-backend-fuzz"],  # noqa: S607
        cwd=workspace,
        env={
            **os.environ,
            "PATH": f"{workspace}{os.pathsep}{os.environ['PATH']}",
            "NEST_DUMP_SIGNING_IDENTITY": identity,
        },
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
