"""Summarize measured evaluation runner latency."""

from apps.ai.evaluation.telemetry.tracker import TelemetryTracker


def summarize_latency(results: list[dict]) -> dict:
    """Aggregate available runner measurements, including failed runs."""
    tracker = TelemetryTracker()
    measured_failed_runs = 0

    for result in results:
        telemetry = result.get("telemetry") or {}
        elapsed_ms = telemetry.get("runner_latency_ms")

        if elapsed_ms is None:
            continue

        if isinstance(elapsed_ms, bool) or not isinstance(elapsed_ms, (int, float)):
            msg = "Runner latency must be a number"
            raise TypeError(msg)

        tracker.record(latency_ms=elapsed_ms)

        if result.get("status") == "failed":
            measured_failed_runs += 1

    count = len(tracker.latencies_ms)

    return {
        "measured_runs": count,
        "unmeasured_runs": len(results) - count,
        "measured_failed_runs": measured_failed_runs,
        "mean_ms": tracker.avg_latency_ms if count else None,
        "p50_ms": tracker.p50_latency_ms if count else None,
        "p95_ms": tracker.p95_latency_ms if count else None,
        "p99_ms": tracker.percentile_latency(99) if count else None,
    }
