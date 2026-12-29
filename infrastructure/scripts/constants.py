"""Shared constants for infrastructure scripts."""

from pathlib import Path

BOOTSTRAP_DIR = Path("infrastructure/bootstrap")
LIVE_DIR = Path("infrastructure/live")
LOCALSTACK_TFBACKEND = "terraform.localstack.tfbackend"
NEST_DUMP_OBJECT_KEY = "nest.dump"
SOURCE_REPO_DIR = Path("/repo")
STATE_DIR = Path("infrastructure/state")
