"""Tests for ``scripts.run_ecs_task`` CLI."""

from unittest.mock import MagicMock, patch

from scripts import run_ecs_task
from scripts.errors import RunnerError


class TestRunEcsTaskMain:
    """Tests for the ``run_ecs_task`` CLI entrypoint."""

    @patch("sys.argv", ["run_ecs_task", "migrate"])
    @patch("scripts.run_ecs_task.EcsTaskRunner")
    def test_main_runs_selected_task(self, mock_runner_cls: MagicMock) -> None:
        mock_runner = mock_runner_cls.return_value

        run_ecs_task.main()

        mock_runner_cls.assert_called_once_with("migrate")
        mock_runner.run.assert_called_once_with()

    @patch("sys.argv", ["run_ecs_task", "migrate"])
    @patch("scripts.run_ecs_task.EcsTaskRunner")
    @patch("sys.exit")
    @patch("sys.stderr.write")
    def test_main_handles_runner_error(
        self,
        mock_stderr_write: MagicMock,
        mock_exit: MagicMock,
        mock_runner_cls: MagicMock,
    ) -> None:
        mock_runner = mock_runner_cls.return_value
        mock_runner.run.side_effect = RunnerError("boom")

        run_ecs_task.main()

        mock_stderr_write.assert_any_call("Error: boom\n")
        mock_exit.assert_called_once_with(1)
