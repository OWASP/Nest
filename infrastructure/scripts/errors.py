"""Shared errors for the infrastructure test runner."""

from __future__ import annotations


class TestRunnerError(Exception):
    """Base error for infrastructure test runner failures."""

    __test__ = False


class CommandNotFoundError(TestRunnerError):
    """Raised when a required executable is missing from PATH."""

    def __init__(self, cmd: str) -> None:
        """Initialize the command not found error.

        Args:
            cmd (str): The name of the missing command.

        """
        super().__init__(f"required command '{cmd}' not found on PATH.")


class MissingAuthTokenError(TestRunnerError):
    """Raised when the LocalStack auth token is missing."""

    def __init__(self) -> None:
        """Initialize the missing auth token error."""
        super().__init__(
            "LOCALSTACK_AUTH_TOKEN environment variable is not set.\n"
            "LocalStack integration tests require a valid auth token to run."
        )
