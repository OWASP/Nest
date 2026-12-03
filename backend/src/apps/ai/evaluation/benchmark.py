"""Identify benchmark executions and their source configuration."""

import os
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from platform import python_version
from uuid import uuid4


# fingerprint identifies the ai code, fixtures and templates used.
def fingerprint_source(root: Path) -> str:
    """Fingerprint Python code and Jinja templates in deterministic order."""
    digest = sha256()

    paths = sorted(
        path for path in root.rglob("*") if path.is_file() and path.suffix in {".py", ".jinja"}
    )

    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")

    return digest.hexdigest()


def create_run_metadata(
    case_id: str,
    scope: str,
    scenarios: list[str],
    repeat: int,
    pause_seconds: float,
) -> dict:
    """Describe one benchmark invocation without capturing credentials."""
    source_root = Path(__file__).resolve().parent.parent

    return {
        "run_id": uuid4().hex,
        "created_at": datetime.now(UTC).isoformat(),
        "case_id": case_id,
        "scope": scope,
        "scenarios": list(scenarios),
        "repeat": repeat,
        "pause_seconds": pause_seconds,
        "warmup_runs": 0,
        "python_version": python_version(),
        "crewai_version": version("crewai"),
        "source_sha256": fingerprint_source(source_root),
        "provider": os.getenv("LLM_PROVIDER", "openai"),
        "model_overrides": {
            name: os.environ[name]
            for name in (
                "OPENAI_MODEL_NAME",
                "GOOGLE_MODEL_NAME",
                "BEDROCK_MODEL_NAME",
                "AWS_DEFAULT_REGION",
                "EMBEDDING_PROVIDER",
            )
            if name in os.environ
        },
    }
