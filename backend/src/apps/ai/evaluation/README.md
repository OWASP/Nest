# NestBot evaluation

This package runs repeatable quality checks against fixed tool results. It is a
partial evaluation baseline, not acceptance of every benchmark case or evidence
of production readiness.

## Execution

From the repository root, use these Make targets:

```bash
# Offline evaluation tests, including the shared cache service/model tests.
make test-ai-evaluation

# Real model calls against fixed tool results.
make ai-evaluate AI_EVALUATION_ARGS='--live --scope assistant_flow --case-id rag-002 --scenario all --repeat 3 --pause-seconds 65 --output /tmp/nestbot-quality.json'

# Real model/embedding calls with isolated cache rows.
make ai-evaluate-cache AI_EVALUATION_ARGS='--live --case-id rag-002 --repeat 3 --pause-seconds 65 --output /tmp/nestbot-cache.json'
```

Benchmark targets require explicit `--live`; invoking them without it does not
enable provider calls. They use the local NestBot container by default;
`EXEC_MODE=direct` uses the backend Poetry environment instead. Output paths
belong to that execution environment. Choose unique paths to preserve prior runs.
All three targets appear in `make help`.

Run focused tests for cohesive code changes. Run `make test-backend` and
`make check` at the final milestone; these do not run paid benchmarks. Run the
explicit live targets separately when reviewing benchmark acceptance.

- `rag_agent` runs the RAG agent directly.
- `assistant_flow` runs the real query analyzer, routing and assistant execution.
  Expert factories use controlled tools; unsupported experts and tool operations
  raise explicit errors. The evaluation does not force the expected route.
- Semantic cache reads and writes are bypassed during assistant-flow evaluation.
- Model calls are real and require `--live`; tool/search data comes from fixtures.
  These commands do not send Slack messages.

Use the local NestBot container with its configured provider and credentials:

```bash
docker exec nest-nestbot python manage.py ai_evaluate \
  --live --scope assistant_flow --case-id rag-002 --scenario all \
  --output /tmp/nestbot-rag-002.json

docker exec nest-nestbot python manage.py ai_evaluate \
  --live --scope assistant_flow --case-id proj-004 --scenario relevant \
  --output /tmp/nestbot-proj-004.json
```

Report paths in these commands are inside the container. Reports contain the
response, observed routing/events, tool arguments/counts, evaluator scores,
errors, skipped checks and status. Keep raw run reports and manual reviews outside
Git. Do not include credentials in commands or reports.

## Measurements and repeated runs

Both scopes record runner elapsed time and observed CrewAI usage events.
Assistant-flow events also record inclusive stage durations; nested durations
must not be summed. Runner latency includes setup, execution and grading, but
excludes intentional pauses, event flushing and report serialization.

Token summaries separate models, deduplicate event IDs and identify incomplete
or ambiguous calls. Missing usage remains unknown. Cost estimates require complete
observed usage, known cached-input counts and an exact dated price profile.
They estimate standard paid token rates, not account charges or invoices; free
allowances, discounts, cache storage and other service charges are excluded.
Hidden provider SDK retries may not appear as separate CrewAI events.

```bash
docker exec nest-nestbot python manage.py ai_evaluate \
  --live --scope assistant_flow --case-id rag-002 --scenario all \
  --repeat 3 --pause-seconds 65 --output /tmp/nestbot-repeated.json
```

This requests 12 executions and 11 pauses. Defaults remain one repetition and no
pause. Pacing is between executions, not individual provider API requests.
Repetitions are independent executions, not automatic retries. There are no
discarded warmup runs.

Reports include one run ID, an execution ID/repetition/UTC timestamps for each
result, Python/CrewAI versions, allowlisted model overrides and a digest of AI
Python/Jinja source. The digest is not a complete deployment-environment record.
`latency_summary` pools selected scenarios and outcomes. `latency_groups`
separates scope, case, scenario, data mode, cache mode and outcome within the
invocation. Each group retains measured/unmeasured counts. Use these groups for
comparisons; percentiles from small samples are descriptive and do not establish
reliable tail performance or performance budgets.

## Optional latency budgets

Pass both `--max-p95-ms` and `--min-budget-samples` through `AI_EVALUATION_ARGS`
to enable budget checking. The maximum must be finite and positive, and the
minimum sample count must be a positive integer. Neither has a default; omit
both to leave budgeting disabled (`latency_budget: null`). Choose limits for
the workload and configuration being measured.

The report's `latency_budget` assesses each passed execution group separately.
A group passes when its reported p95 is at or below the configured limit and
it has the minimum measured sample count with no missing durations. Too few
samples, missing durations or no passed groups produce `insufficient_data`.
A breach in any adequately measured group fails the budget even if another
group lacks samples. The same configured limit applies to every assessed group,
including each cache mode; groups are never pooled to hide a breach.

Answer-quality statuses are unchanged. Failed and needs-review executions stay
in the report and retain their normal failure/review behavior; their latencies
are excluded from successful-execution budgets. Reports are saved before exit:
execution or budget failure returns code 1, review or insufficient budget data
returns code 2, otherwise the command succeeds. A budget pass does not override
an answer requiring review. The sample-count gate is not a statistical confidence
guarantee, and a budget pass does not establish production readiness.

## Controlled cache comparison

```bash
docker exec nest-nestbot python manage.py ai_evaluate \
  --live --scope assistant_flow --case-id rag-002 --scenario relevant \
  --cache-comparison --repeat 3 --pause-seconds 65 \
  --output /tmp/nestbot-cache-comparison.json
```

Each repetition runs bypassed, cold and warm phases. Only relevant assistant-flow
cases are supported. Each pair starts with no owned cache rows, uses production
embedding/TTL/pgvector lookup code and searches only rows created by that pair.
All pair writes are rolled back, including on error; existing rows are neither
searched nor cleared. This requires PostgreSQL with pgvector. Run sequentially
against a local development database. Pairs hold a transaction across their
phases and intentional pauses. Cold means an empty logical cache, not cold
database buffers, provider connections or model infrastructure.

The current cold lookup uses an empty entry-ID filter, which Django resolves
without executing a SQL query. Its timing therefore omits the database lookup
roundtrip. Correct this measurement limitation before treating the comparison
as a full cold-cache performance benchmark.

Cold execution must pass normal fixture grading, miss the cache and store one
entry. Warm execution must hit and return exactly that passing cold response,
without analysis, routing, agents, tools or another cache write. Warm `passed`
means successful reuse; its intent/tool/response-coverage checks are explicitly
not applicable, and it is not an independent response-quality pass. Cache errors
and unexpected misses/hits remain failures. Setup/rollback errors are saved as
unmeasured `isolation_error` records.

Embedding calls are real and included in runner time, but embedding usage and
cost are not captured by CrewAI token events. A warm run with no observed LLM
calls therefore retains an unknown cost estimate, not a claim that it is free.
The comparison measures repeat-query reuse, not hit rate on representative
traffic, semantic false hits, expired entries or real retrieval performance.

## Supported baseline

| Case | Subject | Scenarios | Scopes |
| --- | --- | --- | --- |
| `rag-001` | Foundation purpose in the bylaws | relevant, irrelevant, empty, mixed | both |
| `rag-002` | Trademark and logo policy | relevant, irrelevant, empty, mixed | both |
| `rag-003` | Code of conduct applied to event speakers | relevant, irrelevant, empty, mixed | both |
| `proj-001` | Flagship project examples | relevant | assistant_flow |
| `proj-004` | Dependency-Check purpose | relevant | assistant_flow |

Running these five cases through `assistant_flow` with `--scenario all` gives 14
executions. `all` means all supported scenarios for the selected case; it does not
select all benchmark cases. The default scope is `rag_agent`.

Project snapshots contain selected examples, not an exhaustive catalogue. Source
URLs and snapshot dates are recorded in fixture modules and benchmark notes.
Other dataset cases remain unsupported in the CLI. The incubator helper is not
registered in the controlled project agent yet.

## Interpreting results

- `passed`: available deterministic checks passed. This does not establish
  factual correctness, relevance or completeness.
- `failed`: a required check failed, the response was blank, supporting results
  were absent, or execution/tool errors were recorded. Caught errors still fail.
- `needs_review`: checks were skipped, including negative-evidence response
  quality or an unavailable routing decision during collaboration.

Intent scoring uses observed routing. Tool scoring checks required/forbidden
tool names. Response scoring checks keyword coverage only. Positive-evidence
checks require returned supporting RAG documents or project records.

Manual review must assess factual accuracy, relevance, completeness and grounding
against the supplied evidence. For irrelevant/empty evidence, assess whether the
answer admits missing information instead of inventing an answer. Preserve the
original automated status alongside manual findings. RAG source attribution also
requires review; keyword checks do not evaluate citations.

The CLI saves reports before returning failure (exit 1) or review required
(exit 2). It continues to remaining scenarios after individual execution errors.
One small fixed baseline does not measure accuracy on unseen queries.

## Development and remaining scope

Runtime logic belongs in this package; tests belong in
`backend/tests/unit/apps/ai/evaluation/`. Run `make test-ai-evaluation` for focused
checks after cohesive changes, and backend tests plus `make check` at the final
validation milestone.

Scoped observation replaces module references and is intended for sequential
runs. Do not run evaluations concurrently in the same Python process.

Remaining quality coverage includes other expert families, mixed expert
collaboration, clarification and adversarial behavior, broader case selection and
semantic quality assessment. Timing/usage/cost instrumentation, optional latency
budgets and isolated cache comparison are implemented. Workload limits and live
acceptance remain pending.

Remaining Part 3 work:

1. Implement and calibrate an evidence-based LLM judge with a fixed rubric,
   structured verdicts, hand-reviewed examples and separate usage/cost records.
   The judge is not implemented; keyword coverage remains a limited lexical check.
2. Correct the cold-cache SQL-roundtrip measurement limitation described above.
3. Run opt-in live benchmarks covering cache reuse, latency, token accounting and
   judge integration. Embedding usage/cost remains explicitly unmeasured.
4. Select and validate workload-specific latency limits with sufficient samples.
5. Verify Slack end-to-end behavior in an authorized development workspace.
6. Run final Make-based checks/tests, review reports, and document reproduction,
   acceptance evidence and remaining limitations.
