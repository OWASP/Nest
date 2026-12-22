"""Pytest configuration and report writer for NestBot evaluation."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from configurations import importer

# Skip NinjaAPI registry check when workers inherit NinjaAPI._registry.
os.environ.setdefault("NINJA_SKIP_REGISTRY", "1")


@pytest.fixture(scope="session", autouse=True)
def django_configurations_setup():
    """Install Django configurations before tests run."""
    importer.install()


@pytest.fixture(scope="session")
def evaluation_report():
    """Collect case records and write the session summary on teardown."""
    results: list[dict] = []
    yield results

    # TODO(Mr-Rahul-Paul): read the provider and model from get_llm().
    provider = os.getenv("LLM_PROVIDER") or None
    model = os.getenv(f"{provider.upper()}_MODEL_NAME") if provider else None
    passed = sum(1 for result in results if result["status"] == "passed")
    report = {
        "results": results,
        "run": {
            "created_at": datetime.now(UTC).isoformat(),
            "model": model,
            "provider": provider,
        },
        "summary": {"failed": len(results) - passed, "passed": passed, "total": len(results)},
    }
    if report_path := os.getenv("EVALUATION_REPORT"):
        Path(report_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
        )
