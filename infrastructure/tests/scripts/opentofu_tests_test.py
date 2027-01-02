"""Tests for ``scripts.opentofu_tests``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from scripts.commands import CommandRunner
from scripts.errors import TestRunnerError
from scripts.opentofu_tests import SEARCH_PATHS, ExecutionMode, OpenTofuTests


class TestExecutionMode:
    """Tests for ``ExecutionMode``."""

    def test_execution_mode_members(self) -> None:
        """Verify the ExecutionMode enum only contains the expected execution modes."""
        expected = {ExecutionMode.UNIT, ExecutionMode.INTEGRATION}
        actual = set(ExecutionMode)
        assert actual == expected


class TestOpenTofuTests:
    """Tests for ``OpenTofuTests``."""

    def test_search_paths_include_expected_roots(self) -> None:
        """Verify default SEARCH_PATHS include bootstrap, modules, and state."""
        assert SEARCH_PATHS == (
            "infrastructure/bootstrap",
            "infrastructure/modules",
            "infrastructure/state",
        )

    @patch("pathlib.Path.exists")
    @patch("os.walk")
    @patch("pathlib.Path.iterdir")
    def test_discover_and_run_unit(
        self,
        mock_iterdir: MagicMock,
        mock_walk: MagicMock,
        mock_exists: MagicMock,
    ) -> None:
        mock_exists.return_value = True
        mock_walk.return_value = [
            ("infrastructure/modules/storage", ["tests"], []),
            ("infrastructure/modules/storage/tests", [], []),
        ]

        def fake_file(name: str) -> MagicMock:
            entry = MagicMock()
            entry.name = name
            entry.is_file.return_value = True
            return entry

        mock_iterdir.return_value = [
            fake_file("integration.tftest.hcl"),
            fake_file("unit.tftest.hcl"),
        ]

        commands = MagicMock(spec=CommandRunner)
        commands.run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        OpenTofuTests(commands).discover_and_run(ExecutionMode.UNIT)

        commands.run.assert_any_call(
            "tofu",
            "-chdir=infrastructure/modules/storage",
            "init",
            "-backend=false",
            "-input=false",
            check=False,
            capture_output=True,
        )
        commands.run.assert_any_call(
            "tofu",
            "-chdir=infrastructure/modules/storage",
            "test",
            "-filter=tests/unit.tftest.hcl",
            check=False,
            capture_output=True,
        )

    @patch("pathlib.Path.exists")
    @patch("os.walk")
    @patch("pathlib.Path.iterdir")
    def test_discover_and_run_empty(
        self,
        mock_iterdir: MagicMock,
        mock_walk: MagicMock,
        mock_exists: MagicMock,
    ) -> None:
        mock_exists.return_value = True
        mock_walk.return_value = [
            ("infrastructure/modules/storage", ["tests"], []),
        ]
        # Return no matching files
        mock_iterdir.return_value = []

        commands = MagicMock(spec=CommandRunner)
        with pytest.raises(TestRunnerError, match="No unit tests were found"):
            OpenTofuTests(commands).discover_and_run(ExecutionMode.UNIT)

    @patch("pathlib.Path.iterdir")
    def test_find_test_files_error(self, mock_iterdir: MagicMock) -> None:
        mock_iterdir.side_effect = OSError("Permission denied")
        opentofu_tests = OpenTofuTests()
        with pytest.raises(TestRunnerError, match="could not read /dummy/dir"):
            opentofu_tests.find_test_files("/dummy/dir", ExecutionMode.UNIT)

    @pytest.mark.parametrize(
        ("filename", "mode", "expected"),
        [
            ("unit.tftest.hcl", ExecutionMode.UNIT, True),
            ("foo.unit.tftest.hcl", ExecutionMode.UNIT, True),
            ("integration.tftest.hcl", ExecutionMode.UNIT, False),
            ("foo.integration.tftest.hcl", ExecutionMode.UNIT, False),
            ("random.tftest.hcl", ExecutionMode.UNIT, False),
            ("integration.tftest.hcl", ExecutionMode.INTEGRATION, True),
            ("foo.integration.tftest.hcl", ExecutionMode.INTEGRATION, True),
            ("unit.tftest.hcl", ExecutionMode.INTEGRATION, False),
            ("foo.unit.tftest.hcl", ExecutionMode.INTEGRATION, False),
            ("random.tftest.hcl", ExecutionMode.INTEGRATION, False),
            ("not_a_test.hcl", ExecutionMode.UNIT, False),
            ("unit.tftest.json", ExecutionMode.UNIT, False),
        ],
    )
    def test_match_test_mode(self, filename: str, mode: ExecutionMode, expected: bool) -> None:
        assert OpenTofuTests.match_test_mode(filename, mode) is expected

    def test_run_module_tests_init_failure(self) -> None:
        commands = MagicMock(spec=CommandRunner)
        commands.run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="Error: Failed to query available provider packages",
        )
        opentofu_tests = OpenTofuTests(commands)
        with pytest.raises(TestRunnerError, match="tofu init failed in dummy_dir") as exc_info:
            opentofu_tests.run_module_tests("dummy_dir", ["unit.tftest.hcl"])
        assert "Failed to query available provider packages" in str(exc_info.value)

    def test_run_module_tests_test_failure(self) -> None:
        commands = MagicMock(spec=CommandRunner)
        commands.run.side_effect = [
            MagicMock(returncode=0, stdout="OpenTofu initialized!\n", stderr=""),
            MagicMock(
                returncode=1,
                stdout="tests/unit.tftest.hcl... fail\n",
                stderr="Error: test failed\n",
            ),
        ]
        opentofu_tests = OpenTofuTests(commands)
        with pytest.raises(TestRunnerError, match="tofu test failed in dummy_dir") as exc_info:
            opentofu_tests.run_module_tests("dummy_dir", ["unit.tftest.hcl"])
        assert "tests/unit.tftest.hcl... fail" in str(exc_info.value)
        assert "Error: test failed" in str(exc_info.value)
