"""Infrastructure test orchestration utilities."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from scripts.commands import CommandRunner
from scripts.localstack import LocalStack, OverrideManager
from scripts.opentofu_tests import ExecutionMode, OpenTofuTests
from scripts.utils import chdir_repository_root, configure_opentofu_cache, set_temporary_env

logger = logging.getLogger(__name__)


class InfrastructureTestRunner:
    """Infrastructure test runner orchestrator."""

    def __init__(
        self,
        root_dir: Path | None = None,
        *,
        commands: CommandRunner | None = None,
        localstack: LocalStack | None = None,
        overrides: OverrideManager | None = None,
        opentofu_tests: OpenTofuTests | None = None,
    ) -> None:
        """Initialize the infrastructure test runner.

        Args:
            root_dir (Path, optional): The root directory of the project.
            commands (CommandRunner, optional): Command runner instance.
            localstack (LocalStack, optional): LocalStack manager instance.
            overrides (OverrideManager, optional): OpenTofu override manager instance.
            opentofu_tests (OpenTofuTests, optional): OpenTofu test discovery and
                execution instance.

        """
        self.root_dir = root_dir or Path(__file__).resolve().parent.parent.parent
        self.commands = commands or CommandRunner()
        self.localstack = localstack or LocalStack(self.commands)
        self.overrides = overrides or OverrideManager()
        self.opentofu_tests = opentofu_tests or OpenTofuTests(self.commands)

    def configure_environment(self) -> None:
        """Change to the repo root and configure the OpenTofu plugin cache."""
        chdir_repository_root(self.root_dir)
        try:
            configure_opentofu_cache()
        except OSError as exc:
            logger.warning("Could not configure TF_PLUGIN_CACHE_DIR: %s", exc)

    def print_localstack_tag(self) -> None:
        """Print the LocalStack image tag from the Dockerfile."""
        _, tag = self.localstack.image_info(self.root_dir)
        sys.stdout.write(f"{tag}\n")

    def print_localstack_image(self) -> None:
        """Print the full LocalStack image reference from the Dockerfile."""
        full_image, _ = self.localstack.image_info(self.root_dir)
        sys.stdout.write(f"{full_image}\n")

    def run_unit(self) -> None:
        """Run OpenTofu unit tests."""
        self.commands.require("tofu")
        self.opentofu_tests.discover_and_run(ExecutionMode.UNIT)
        logger.info("All unit tests executed successfully!")

    def run_integration(self) -> None:
        """Run OpenTofu integration tests against LocalStack."""
        self.commands.require("tofu")
        self.overrides.check_absent()

        localstack_started = False
        try:
            if self.localstack.healthy():
                logger.info(
                    "Using already running LocalStack instance at %s.",
                    self.localstack.api_url,
                )
            elif self.localstack.can_start_container:
                logger.info(
                    "LocalStack is not running on port %s. Attempting to start it...",
                    self.localstack.port,
                )
                full_image, _ = self.localstack.image_info(self.root_dir)
                self.localstack.start(full_image)
                localstack_started = True
            else:
                logger.info(
                    "Waiting for external LocalStack at %s...",
                    self.localstack.api_url,
                )

            # Always wait: /_localstack/info can succeed before the Pro license activates.
            self.localstack.wait_ready()
            with (
                set_temporary_env("AWS_ACCESS_KEY_ID", "test"),
                set_temporary_env("AWS_ENDPOINT_URL", self.localstack.api_url),
                set_temporary_env(
                    "AWS_ENDPOINT_URL_S3_CONTROL", self.localstack.s3_control_api_url
                ),
                set_temporary_env("AWS_SECRET_ACCESS_KEY", "test"),
            ):
                self.overrides.write()
                self.opentofu_tests.discover_and_run(ExecutionMode.INTEGRATION)
                logger.info("All integration tests executed successfully!")
        finally:
            try:
                self.overrides.cleanup()
            finally:
                if localstack_started:
                    self.localstack.stop()
