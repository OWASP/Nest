"""ECS task runner CLI."""

from __future__ import annotations

import argparse
import logging
import sys

from scripts.ecs_task_runner import EcsTaskRunner
from scripts.errors import RunnerError


def main() -> None:
    """Execute the ECS task runner."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    parser = argparse.ArgumentParser(description="ECS task runner")
    parser.add_argument(
        "task",
        help="ECS task name to run",
    )
    args = parser.parse_args()

    try:
        EcsTaskRunner(args.task).run()
    except RunnerError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
