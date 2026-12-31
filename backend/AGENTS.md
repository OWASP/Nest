# Backend

Follow the [repository guide](../AGENTS.md). Update this guide when a documented backend path, command, validation step, or service contract changes.

## Django apps and routing

Start with the Django app that owns the behavior under [src/apps/](src/apps/). The `github` app owns imported GitHub entities. The `owasp` app owns OWASP projects, chapters, committees, and related data. The `mentorship` app owns programs, modules, and assignments. The `nest` app owns Nest users and session operations.

- Use [Django URL routing](src/settings/urls.py) to find the entry point. The [GraphQL schema](src/settings/graphql.py) composes query and mutation classes from the apps. Place new domain behavior with the app that owns it and use the schema to expose it.
- Public REST routes live under [api/rest/v0/](src/apps/api/rest/v0/). Keep the `ApiKey` auth class name stable because it determines the SDK's `api_key` parameter. Give new operations a unique `operationId` and review the OpenAPI contract when changing output.
- Make setup and environment changes in the appropriate [settings module](src/settings/) and update the [example environment](.env.example) and [environment docs](README.md#environment-variables) when contributors need to configure a new value. Follow the [Python docstring conventions](../.agents/skills/python-docstrings/SKILL.md).

## API permissions and queries

- Enforce permissions in Django. For example, changes to mentorship mutations should preserve the program and module role checks and the lookup within that module. Keep denial tests for authenticated users who lack the required role or object access.
- In mentorship, GitHub issue numbers identify issues only within a repository. Use the [validated Relay issue ID](src/apps/mentorship/api/internal/utils.py) and the module's issue relationship for lookups. When changing issue selection or assignment, test two repositories with the same issue number.
- Review list resolvers for query cost as well as response shape. Keep existing pagination bounds and use relation-loading patterns such as the `select_related` and `prefetch_related` hints in [IssueNode](src/apps/github/api/internal/nodes/issue.py) when resolving related rows.
- Follow the [async GraphQL resolver guide](../.agents/skills/async-design/SKILL.md) when converting synchronous GraphQL resolvers to asynchronous or avoiding `SynchronousOnlyOperation` under `AsyncGraphQLView`.
- Follow the root [GraphQL codegen workflow](../AGENTS.md#frontend-and-backend-api-contract) for changes to schema types or fields. Keep introspection restricted to the environments allowed by the schema configuration.

## Models and migrations

- Review the model and migration together. Generate migrations with `make migration` and apply them to the running local database with `make migrate`. Check dependencies on the current branch when multiple migrations touch the same app.
- For a rename or backfill, verify the migration against existing rows and check what the reverse operation does. Use historical models in data migrations so a later model edit leaves old migrations runnable. Keep applied migration history intact when adding a follow-up.

## Data sync and search

- Keep OWASP and GitHub data writes in their management commands and model or sync helpers. [Data Make targets](make/data.mk) define the update, enrichment, and indexing sequence. Use local fixtures and mock upstream responses in tests.
- Preserve the difference between a complete catalog read and a failed or partial fetch. Only a complete pass can justify deactivating an entity that is missing from the catalog. The [project sync tests](tests/unit/apps/owasp/management/commands/owasp_sync_projects_test.py) cover both fetch failure and offset runs.
- When changing indexed fields, filters, or sorting, check the owning app's index definitions, the [Django search proxy](src/apps/core/api/internal/algolia.py), and its frontend callers. A field can be present in Django and still be absent from search results.

## Background workers and NestBot

- For queued jobs, trace the enqueue call, [Django queue settings](src/settings/base.py), and the worker command in [local Compose](../docker-compose/local/compose.yaml). Test the enqueue decision and the job's behavior separately. If a scheduled management command changes, also check how the [ECS task module](../infrastructure/modules/tasks/) invokes it.
- For NestBot changes, follow the [bot guide](src/apps/slack/README.md) and [local Slack setup](../CONTRIBUTING.md#nestbot-development). Use the matching [Slack tests](tests/unit/apps/slack/) for command, event, and interaction changes. Use a development Slack workspace for live checks.

## Tests

- Put pytest tests in `*_test.py` files in the matching app subtree under [tests/unit/apps/](tests/unit/apps/). Follow the existing settings override and fixture patterns. [Test settings](src/settings/test.py) use an in-memory cache. Use the Redis-backed local stack to verify behavior that depends on Redis.
- Run `make test-backend` from the repository root. The [pytest and coverage configuration](pyproject.toml) defines the suite's settings and coverage requirements. If the behavior depends on the HTTP stack, a database migration, or a worker, verify through that entry point as well.
