---
name: async-design
description: >-
  Convert synchronous Strawberry GraphQL resolvers (queries, mutations, and node
  fields) to asynchronous in OWASP Nest. Use automatically when writing,
  reviewing, or fixing synchronous GraphQL resolvers that may raise Django's
  SynchronousOnlyOperation (such as calling synchronous Django ORM operations
  like `get`, evaluating a lazy queryset early before returning, accessing lazy
  relations or `request.user`, or using `IsAuthenticated`), or whenever the user
  explicitly asks to convert any synchronous GraphQL resolver to asynchronous.
---

# Async GraphQL Resolver Design

OWASP Nest serves GraphQL through `NestGraphQLView(AsyncGraphQLView)` with
`DjangoOptimizerExtension` (`backend/src/settings/graphql.py`). Resolvers
execute inside an async event loop where synchronous Django database operations
raise `SynchronousOnlyOperation`.

Reference implementations in this repository:

- `backend/src/apps/github/api/internal/nodes/issue.py`: Node combining
  synchronous `@strawberry_django.field` resolvers (requiring optimizer-resolved
  querysets or producer-applied `select_related` / `prefetch_related`) alongside
  asynchronous DataLoader resolvers.
- `backend/src/apps/mentorship/api/internal/nodes/module.py`: Asynchronous node
  resolvers demonstrating Nest's conversion patterns for synchronous ORM calls,
  early queryset evaluation, `request.user`, lazy relations, and model helpers.

For full before-and-after code and unit test examples, see
[conversion examples](./references/examples.md).

## 1. Decide Which Resolvers to Convert

### Automatic / Selective Mode (Default)

When auditing a file, implementing a new resolver, or asked to convert
resolvers that risk `SynchronousOnlyOperation`, convert a synchronous resolver
(`def`) to `async def` if it does **any** of the following:

- **Direct synchronous Django DB/ORM calls**: `.get()`, `.first()`, `.last()`,
  `.earliest()`, `.latest()`, `.count()`, `.exists()`, `.contains()`,
  `.aggregate()`, `.in_bulk()`, `.create()`, `.get_or_create()`,
  `.update_or_create()`, `.update()`, `.delete()`, `.bulk_create()`,
  `.bulk_update()`, `obj.save()`, `obj.delete()`, `obj.refresh_from_db()`,
  many-to-many `.add()` / `.remove()` / `.set()` / `.clear()`,
  `@transaction.atomic`, `with transaction.atomic():`, or `.select_for_update()`.
- **Early synchronous evaluation of a lazy `QuerySet` before returning**:
  `list(qs)`, `set(qs)`, `tuple(qs)`, `sorted(qs)`, `len(qs)`, `bool(qs)`,
  `any(qs)`, `all(qs)`, `for item in qs:`, `[... for item in qs]`, or
  single-item indexing `qs[0]` (slicing `qs[offset:limit]` remains lazy).
- **Un-cached lazy model relations or deferred fields**: Accessing ForeignKey,
  OneToOne, reverse, or many-to-many attributes (e.g., `self.project`,
  `user.github_user`, `getattr(user, "github_user", None)`, `self.mentors.all()`)
  that are not guaranteed to be pre-loaded (either via
  `@strawberry_django.field(select_related=..., prefetch_related=..., only=...)`
  on an optimizer-resolved `QuerySet`, or explicitly by the DataLoader or list
  producer).
- **Synchronous request/session/auth access**: Reading
  `info.context.request.user` or calling synchronous `django.contrib.auth.login`
  / `logout`.
- **Synchronous helpers that query the DB**: Calling model methods, properties,
  or utility helpers that execute queries (e.g., `program.has_admin(user)`,
  `module.has_mentor(user)`, `Project.get_by_key(...)`,
  `github_user.is_project_leader`, `ApiKey.create(...)`).
- **Synchronous `IsAuthenticated` permission class**:
  `permission_classes=[IsAuthenticated]` executes `has_permission` directly on
  the event loop even on `@strawberry_django.field`, reading
  `info.context.request.user.is_authenticated` synchronously.
- **Plain `@strawberry.field` / `@strawberry.mutation` returning an unevaluated
  `QuerySet` or manager**: Plain Strawberry fields do not apply
  `StrawberryDjangoField`'s async queryset hook.

**Keep synchronous (skip automatic conversion)** when a resolver is safe under
`AsyncGraphQLView`:

- Reads only in-memory attributes (e.g., `ModuleNode.user_role` returning
  `getattr(self, "user_role", None)`).
- Uses `@strawberry_django.field(only=..., select_related=..., prefetch_related=...)`
  on a `@strawberry_django.type` node where every accessed field or relation is
  covered by those hints and no extra DB call is made. Optimizer hints apply
  only to instances loaded from a `QuerySet` that `DjangoOptimizerExtension`
  resolves; DataLoader and other list or instance producers bypass the
  optimizer and must apply the necessary `only`, `select_related`, and
  `prefetch_related` hints themselves.
- Uses `@strawberry_django.field` and only builds and returns an unevaluated
  lazy `QuerySet` (e.g., `filter()`, `order_by()`, `annotate()`, `[:limit]`)
  with no early evaluation, no direct DB execution, no `request.user`, and no
  synchronous `IsAuthenticated`.

### Explicit User Request (Always Convert)

If the user explicitly asks to convert a specific synchronous resolver (or all
synchronous resolvers in a class or file), **always convert it to `async def`**
even when it would not raise `SynchronousOnlyOperation`. Keep existing
optimizer hints (`only`, `select_related`, `prefetch_related`), field names,
and return types intact, and update matching unit tests accordingly.

## 2. Inspect Before Editing

1. **Trace all helper calls** inside the target resolver (model methods,
   properties, manager methods, module helpers) to uncover hidden DB queries.
2. **Check callers of every helper you plan to make async**:
   - If all callers are async resolvers (e.g., private mutation helpers),
     convert the helper to `async def` and `await` it.
   - If any caller is synchronous (management commands, REST endpoints, model
     code, or other sync resolvers), keep the helper synchronous and call it
     with `await sync_to_async(helper)(...)`.
3. **Check stacked decorators** (such as `@transaction.atomic` or custom input
   validation decorators) for async compatibility.
4. **Find all tests** that invoke the resolver or modified helpers under
   `backend/tests/`.

## 3. Conversion Rules

Prefer native Django async ORM methods first; fall back to
`from asgiref.sync import sync_to_async` when no native async API exists or
when calling shared synchronous helpers.

| Synchronous Pattern | Asynchronous Replacement |
| --- | --- |
| `def resolver(self, ...)` | `async def resolver(self, ...)` |
| `permission_classes=[IsAuthenticated]` | `permission_classes=[IsAuthenticatedAsync]` (`apps.nest.api.internal.permissions`) |
| `info.context.request.user` | `await info.context.request.auser()` |
| `qs.get(...)` / `.first()` / `.last()` | `await qs.aget(...)` / `.afirst()` / `.alast()` |
| `qs.earliest(...)` / `.latest(...)` | `await qs.aearliest(...)` / `.alatest(...)` |
| `qs.count()` / `.exists()` / `.contains(...)` | `await qs.acount()` / `.aexists()` / `.acontains(...)` |
| `qs.aggregate(...)` / `.in_bulk(...)` | `await qs.aaggregate(...)` / `.ain_bulk(...)` |
| `Model.objects.create(...)` / `.get_or_create(...)` / `.update_or_create(...)` | `await Model.objects.acreate(...)` / `.aget_or_create(...)` / `.aupdate_or_create(...)` |
| `qs.update(...)` / `qs.delete()` | `await qs.aupdate(...)` / `await qs.adelete()` |
| `obj.save(...)` / `obj.delete()` / `obj.refresh_from_db()` | `await obj.asave(...)` / `await obj.adelete()` / `await obj.arefresh_from_db()` |
| `Model.objects.bulk_create(...)` / `.bulk_update(...)` | `await Model.objects.abulk_create(...)` / `.abulk_update(...)` (or `await sync_to_async(...)`) |
| `m2m.add(...)` / `.remove(...)` / `.set(...)` / `.clear()` | `await m2m.aadd(...)` / `.aremove(...)` / `.aset(...)` / `.aclear()` |
| `list(qs)` / `[f(x) for x in qs]` | `[x async for x in qs]` / `[f(x) async for x in qs]` |
| `set(qs)` | `{x async for x in qs}` |
| `tuple(qs)` | `tuple([x async for x in qs])` |
| `sorted(qs)` | `sorted([x async for x in qs])` |
| `any(qs)` / `any(cond(x) for x in qs)` | `any([x async for x in qs])` / `any([cond(x) async for x in qs])`, or an `async for` loop with early `break`/`return` to preserve short-circuiting (`await qs.aexists()` for plain queryset non-emptiness) |
| `all(qs)` / `all(cond(x) for x in qs)` | `all([x async for x in qs])` / `all([cond(x) async for x in qs])`, or an `async for` loop with early `break`/`return` to preserve short-circuiting |
| `for row in qs:` | `async for row in qs:` |
| `if not qs:` (non-prefetched) | `if not await qs.aexists():` (or materialize first and check `if not items:`) |
| `self.project` / `root.github_user` (un-cached FK/O2O) | Add `.select_related(...)` to the query, or `await sync_to_async(lambda: self.project)()` |
| `getattr(user, "github_user", None)` | `await sync_to_async(getattr)(user, "github_user", None)  # type: ignore[call-arg]` |
| `obj.sync_db_method(arg)` | `await sync_to_async(obj.sync_db_method)(arg)` |
| `login(request, user)` / `logout(request)` | `await alogin(request, user)` / `await alogout(request)` (or `await sync_to_async(login)(...)`) |

## 4. Critical Pitfalls

- **Never return a lazy `QuerySet` from an `async def` plain
  `@strawberry.field` or `@strawberry.mutation`**: `DjangoOptimizerExtension`
  does not unwrap coroutines and `StrawberryField` has no queryset hook, so
  GraphQL iterates the queryset synchronously and raises
  `SynchronousOnlyOperation`. Materialize with `[item async for item in qs]`,
  or use `@strawberry_django.field` when returning a Django `QuerySet` so
  `StrawberryDjangoField` awaits, optimizes (for `@strawberry_django.type`
  nodes), and fetches it safely.
- **Keep relations pre-loaded inside `async for`**: When accessing a related
  object inside an async comprehension (e.g.,
  `[interest.user async for interest in qs]`), include
  `.select_related("user")` on `qs` so attribute access does not trigger a
  synchronous query.
- **Handle `@transaction.atomic`, `with transaction.atomic():`, and
  `.select_for_update()`**: Django transactions cannot wrap `async def`
  directly.
  - When multi-write atomicity or row locking is required (paired writes that
    must roll back together, `select_for_update()`, or `clean()` +
    `validate_unique_setup()`), move the atomic DB unit into a synchronous
    helper decorated with `@transaction.atomic` (or using
    `with transaction.atomic():`) and invoke it with
    `await sync_to_async(_helper)(...)`.
  - When atomicity is not needed, remove `@transaction.atomic` /
    `.select_for_update()` and use native async ORM calls. If rollback
    requirements are unclear, ask the contributor before removing a transaction.
- **Bind loop variables in lambdas**: Inside loops, write
  `await sync_to_async(lambda item=item: item.rel)()` instead of capturing the
  loop variable directly (prevents late-binding bugs and satisfies Ruff `B023`).
- **Avoid `sync_to_async(list)` / `sync_to_async(set)` when an async
  comprehension works**: `[x async for x in qs]` and `{x async for x in qs}`
  avoid both a thread hop and mypy `# type: ignore[call-arg]`.
- **Do not pass bare async generators to sync built-ins (`tuple`, `any`, `all`,
  `sorted`)**: Expressions like `any(cond(x) async for x in qs)` create an
  `async_generator` and raise `TypeError` at runtime. Use a bracketed async
  list comprehension (`tuple([x async for x in qs])`,
  `any([cond(x) async for x in qs])`, `all([cond(x) async for x in qs])`), or
  preserve short-circuiting with an `async for` loop:

  ```python
  has_match = False
  async for item in qs:
      if condition(item):
          has_match = True
          break
  ```

- **Check custom decorators**: If a custom synchronous decorator wraps a
  converted resolver (e.g., `@validate_pydantic_input`), update it so
  `inspect.iscoroutinefunction` stays `True` and the wrapper awaits the inner
  coroutine.
- **Respect scope and conventions**: Do not introduce new DataLoaders unless
  requested. Preserve GraphQL field names, arguments, and return types. Follow
  `.agents/skills/python-docstrings/SKILL.md` for any added or edited
  docstrings.

## 5. Update Unit Tests

1. Mark affected test methods with `@pytest.mark.asyncio` and `async def`, and
   `await` the resolver call (and any test helper invoking
   `field.base_resolver.wrapped_func`).
2. Replace synchronous ORM mocks with `AsyncMock` for async methods (`aget`,
   `afirst`, `acount`, `aexists`, `acreate`, `aget_or_create`, `asave`,
   `adelete`, `aset`, `aadd`, `aremove`, `abulk_update`) and set
   `info.context.request.auser = AsyncMock(return_value=user)`.
3. Replace mocked lists iterated by `async for` with async generator helpers
   (use `if False: yield` for empty async iterables).
4. Update mock assertions (`assert_awaited_once()`,
   `assert_awaited_once_with(...)`, `assert_not_awaited()`).
5. Keep authorization and denial tests intact, updating any test checking
   `permission_classes` to expect `IsAuthenticatedAsync`.

## 6. Validate

1. Run targeted unit tests for every modified resolver (pass `--no-cov` so the
   single-file run does not fail the repository-wide 95% coverage threshold in
   `backend/pyproject.toml`):

   ```bash
   cd backend && poetry run pytest --no-cov tests/unit/apps/<app>/api/internal/<test_file>.py
   ```

2. Run static checks (Ruff, mypy, spelling, pre-commit) and the backend test
   suite from the repository root:

   ```bash
   make check
   make test-backend
   ```

3. Verify branch coverage stays at or above the 95% threshold in
   `backend/pyproject.toml`. If CSpell flags a newly used Django async method
   name, add it in sorted order to `cspell/custom-dict.txt`. A pure
   sync-to-async conversion does not change the GraphQL schema contract, so
   `make graphql-codegen` is only needed if field names, arguments, or types
   changed.
