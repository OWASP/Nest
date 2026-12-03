from datetime import UTC, datetime
from uuid import UUID

from apps.ai.evaluation.benchmark import create_run_metadata, fingerprint_source


def test_fingerprint_is_stable_and_ignores_other_files(tmp_path):
    (tmp_path / "agent.py").write_text("value = 1\n")
    template = tmp_path / "prompt.jinja"
    template.write_text("Answer from evidence.")
    original = fingerprint_source(tmp_path)
    (tmp_path / "notes.txt").write_text("Not runtime source")
    assert fingerprint_source(tmp_path) == original
    template.write_text("Cite the evidence.")
    assert fingerprint_source(tmp_path) != original
    template.write_text("Answer from evidence.")
    (tmp_path / "agent.py").write_text("value = 2\n")
    assert fingerprint_source(tmp_path) != original


def test_fingerprint_uses_relative_paths_and_stable_order(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    for root, names in ((first, ["a.py", "b.py"]), (second, ["b.py", "a.py"])):
        for name in names:
            (root / name).write_text(name)
    assert fingerprint_source(first) == fingerprint_source(second)
    (second / "a.py").rename(second / "c.py")
    assert fingerprint_source(first) != fingerprint_source(second)


def test_metadata_has_unique_ids_explicit_policy_and_only_allowed_configuration(
    mocker, monkeypatch
):
    monkeypatch.setenv("LLM_PROVIDER", "google")
    monkeypatch.setenv("GOOGLE_MODEL_NAME", "test-model")
    monkeypatch.setenv("DJANGO_GOOGLE_API_KEY", "fake-private-value")
    monkeypatch.setenv("UNRELATED_SETTING", "fake-private-value")
    mocker.patch("apps.ai.evaluation.benchmark.fingerprint_source", return_value="source-digest")
    mocker.patch("apps.ai.evaluation.benchmark.version", return_value="test-version")
    scenarios = ["relevant", "empty"]
    first = create_run_metadata("rag-002", "assistant_flow", scenarios, 3, 65)
    second = create_run_metadata("rag-002", "assistant_flow", scenarios, 3, 65)
    assert UUID(first["run_id"]).version == 4
    assert first["run_id"] != second["run_id"]
    assert datetime.fromisoformat(first["created_at"]).tzinfo == UTC
    assert first["source_sha256"] == "source-digest"
    assert first["crewai_version"] == "test-version"
    assert first["repeat"] == 3
    assert first["pause_seconds"] == 65
    assert first["warmup_runs"] == 0
    assert first["provider"] == "google"
    assert first["model_overrides"]["GOOGLE_MODEL_NAME"] == "test-model"
    assert "fake-private-value" not in str(first)
    scenarios.append("mixed")
    assert first["scenarios"] == ["relevant", "empty"]
