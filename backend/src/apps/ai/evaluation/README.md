# NestBot evaluation

Repeatable quality checks for NestBot against fixed tool/search fixtures. Model
calls are real (opt-in via `--live`); no Slack messages are sent.

## Usage

```bash
make test-ai-evaluation   # offline unit tests
make ai-evaluate AI_EVALUATION_ARGS='--live --scope assistant_flow --case-id rag-002 --scenario all --output /tmp/report.json'
make ai-evaluate-cache AI_EVALUATION_ARGS='--live --case-id rag-002 --repeat 3 --pause-seconds 65 --output /tmp/cache.json'
```

Targets run inside the `nest-nestbot` container by default (`EXEC_MODE=direct`
uses Poetry in `backend/`). Report paths are inside the container; keep reports
out of Git.

Scopes: `rag_agent` (default) runs the RAG agent directly; `assistant_flow` runs
the real analyzer, routing and assistant with controlled tools and no semantic
cache.

Useful flags: `--repeat N`, `--pause-seconds S`, and optional latency budgets
with `--max-p95-ms` plus `--min-budget-samples`.

## Supported cases

| Case | Subject | Scenarios | Scopes |
| --- | --- | --- | --- |
| `rag-001` | Foundation purpose (bylaws) | relevant, irrelevant, empty, mixed | both |
| `rag-002` | Trademark and logo policy | relevant, irrelevant, empty, mixed | both |
| `rag-003` | Code of conduct for event speakers | relevant, irrelevant, empty, mixed | both |
| `proj-001` | Flagship project examples | relevant | assistant_flow |
| `proj-004` | Dependency-Check purpose | relevant | assistant_flow |

## Reports

Each report records the response, routing, tool calls, scores, latency, token
usage and estimated cost (standard rates only, not invoices). The cache
comparison runs bypassed, cold and warm executions in an isolated, rolled-back
scope.

Status values:

- `passed`: deterministic checks passed (keyword coverage, not factual accuracy).
- `failed`: a required check failed or an execution error occurred (exit 1).
- `needs_review`: some checks were skipped; manual review required (exit 2).

## Not yet covered

An LLM judge, other expert families, Slack end-to-end runs and
workload-specific latency limits. Do not run evaluations concurrently in one
process.
