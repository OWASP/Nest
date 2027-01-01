# Async GraphQL Resolver Conversion Examples

Concrete OWASP Nest patterns drawn from the repository's GraphQL nodes,
queries, mutations, and unit tests.

## 1. Working Sync vs Async Resolvers (`IssueNode`)

Source: `backend/src/apps/github/api/internal/nodes/issue.py`.

Keep resolvers synchronous in automatic mode when `@strawberry_django.field`
declares every required relation or field, every producer pre-loads those
fields for direct attribute access on `root` (either via
`DjangoOptimizerExtension` on a returned `QuerySet` or by applying `only`,
`select_related`, and `prefetch_related` on producers that return materialized
instances), and the resolver performs only in-memory reads:

```python
@strawberry_django.field(
    select_related=["repository__organization"],
    only=["repository__organization__login"],
)
def organization_name(self, root: Issue) -> str | None:
    """Resolve organization name."""
    return (
        root.repository.organization.login
        if root.repository and root.repository.organization
        else None
    )


@strawberry_django.field(prefetch_related=["labels"])
def labels(self, root: Issue) -> list[str]:
    """Resolve label names for the issue."""
    return [label.name for label in root.labels.all()]


@strawberry_django.field(prefetch_related=[MERGED_PULL_REQUESTS_PREFETCH])
def is_merged(self, root: Issue) -> bool:
    """Return True if this issue has at least one merged pull request."""
    return bool(getattr(root, "merged_pull_requests", None))
```

When a resolver uses the DataLoader approach instead of reading relations
directly off `root`, it does **not** need `select_related` or
`prefetch_related` on `@strawberry_django.field` or on the parent queryset —
the DataLoader batches and loads the related records asynchronously by key
(e.g., `root.pk`):

```python
@strawberry_django.field
async def pull_requests(
    self, root: Issue, info: Info, limit: int = 4, offset: int = 0
) -> list[PullRequestNode]:
    """Return pull requests linked to this issue."""
    if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
        return []

    offset = max(0, offset)
    return await info.context.github_dataloaders[PULL_REQUESTS_BY_ISSUE_ID_LOADER].load(
        (root.pk, normalized_limit, offset)
    )


@strawberry_django.field
async def interested_users(self, root: Issue, info: Info) -> list[UserNode]:
    """Return all users who have expressed interest in this issue."""
    return await info.context.mentorship_dataloaders[INTERESTED_USERS_BY_ISSUE_ID_LOADER].load(
        root.pk
    )
```

Pure in-memory `@strawberry.field` resolvers also stay synchronous unless the
user explicitly asks to convert them (source:
`backend/src/apps/mentorship/api/internal/nodes/module.py`):

```python
@strawberry.field
def user_role(self) -> str | None:
    """Return the caller's role on this module when a resolver assigned one."""
    return getattr(self, "user_role", None)
```

## 2. Direct ORM Calls and Early Queryset Evaluation (`ModuleNode`)

Source: `backend/src/apps/mentorship/api/internal/nodes/module.py`.

### Materializing a Queryset and `sorted(...)`

Before (raises `SynchronousOnlyOperation`):

```python
@strawberry.field
def available_labels(self) -> list[str]:
    """Return all unique labels from issues linked to this module."""
    label_names = (
        Label.objects.filter(issue__mentorship_modules=self)
        .values_list("name", flat=True)
        .distinct()
    )
    return sorted(label_names)
```

After:

```python
@strawberry.field
async def available_labels(self) -> list[str]:
    """Return all unique labels from issues linked to this module."""
    return sorted(
        [
            name
            async for name in (
                Label.objects.filter(issue__mentorship_modules=self)
                .values_list("name", flat=True)
                .distinct()
            )
        ]
    )
```

### Selecting Related Objects Before `async for`

Always add `.select_related(...)` before reading related attributes inside an
async comprehension:

```python
@strawberry.field
async def interested_users(self, issue_id: GlobalID) -> list[UserNode]:
    """Return users interested in this module's issue identified by its Nest ID."""
    issue_id_list = [
        issue_pk
        async for issue_pk in self.issues.filter(pk=get_issue_pk(issue_id)).values_list(
            "id", flat=True
        )
    ]
    if not issue_id_list:
        return []

    return [
        interest.user
        async for interest in (
            IssueUserInterest.objects.select_related("user")
            .filter(module=self, issue_id__in=issue_id_list)
            .order_by("user__login")
        )
    ]
```

### `count()`, `first()`, `auser()`, Lazy Relations, and Model Helpers

Before:

```python
@strawberry.field
def project_name(self) -> str | None:
    """Get the project name for this module."""
    return self.project.name if self.project else None


@strawberry.field
def issue_by_id(self, info: Info, issue_id: GlobalID) -> IssueNode | None:
    user = info.context.request.user
    is_admin_or_mentor = self.program and (self.program.has_admin(user) or self.has_mentor(user))
    is_mentee = self.has_mentee(user)
    if not is_admin_or_mentor and not is_mentee:
        return None

    issues = (
        self.issues.select_related("repository__organization", "author")
        .prefetch_related(
            "assignees",
            "labels",
            MERGED_PULL_REQUESTS_PREFETCH,
        )
        .filter(pk=get_issue_pk(issue_id))
    )
    if is_mentee and not is_admin_or_mentor:
        github_user = getattr(user, "github_user", None)
        if github_user is None:
            return None
        issues = issues.filter(assignees=github_user)

    return issues.first()
```

After:

```python
@strawberry.field
async def project_name(self) -> str | None:
    """Get the project name for this module."""
    project = await sync_to_async(lambda: self.project)()
    return project.name if project else None


@strawberry.field
async def issue_by_id(self, info: Info, issue_id: GlobalID) -> IssueNode | None:
    user = await info.context.request.auser()
    program = await sync_to_async(lambda: self.program)()
    is_admin_or_mentor = program and (
        await sync_to_async(program.has_admin)(user) or await sync_to_async(self.has_mentor)(user)
    )
    is_mentee = await sync_to_async(self.has_mentee)(user)
    if not is_admin_or_mentor and not is_mentee:
        return None

    issues = (
        self.issues.select_related("repository__organization", "author")
        .prefetch_related(
            "assignees",
            "labels",
            MERGED_PULL_REQUESTS_PREFETCH,
        )
        .filter(pk=get_issue_pk(issue_id))
    )
    if is_mentee and not is_admin_or_mentor:
        github_user = await sync_to_async(getattr)(user, "github_user", None)  # type: ignore[call-arg]
        if github_user is None:
            return None
        issues = issues.filter(assignees=github_user)

    return await issues.afirst()
```

## 3. Queries Returning a Lazy `QuerySet` (`ModuleQuery`, `OrganizationQuery`)

Sources: `backend/src/apps/github/api/internal/queries/organization.py` and
`backend/src/apps/mentorship/api/internal/queries/module.py`.

When an `async def` query resolver returns an unevaluated `QuerySet`, decorate
it with `@strawberry_django.field` so `StrawberryDjangoField` awaits the
coroutine, runs `DjangoOptimizerExtension` (for `@strawberry_django.type`
nodes), and evaluates the queryset safely:

```python
@strawberry_django.field(
    name="managementProgramModules",
    permission_classes=[IsAuthenticatedAsync],
)
async def get_management_program_modules(
    self, info: strawberry.Info, program_key: str
) -> list[ModuleNode]:
    user = await info.context.request.auser()
    try:
        program = await Program.objects.aget(key=program_key)
    except Program.DoesNotExist:
        return []

    if not await sync_to_async(program.user_has_access)(user):
        raise ManagementProgramAccessDeniedError()  # noqa: RSE102

    return (
        Module.objects.filter(program=program)
        .select_related("program", "project")
        .prefetch_related("mentors__github_user")
        .order_by("order", "started_at")
    )
```

For single-object `.get()` queries:

```python
@strawberry_django.field
async def organization(self, *, login: str) -> OrganizationNode | None:
    """Resolve organization by login."""
    try:
        return await Organization.objects.aget(is_owasp_related_organization=True, login=login)
    except Organization.DoesNotExist:
        return None
```

## 4. Mutations, Permissions, and `transaction.atomic`

Sources: `backend/src/apps/mentorship/api/internal/mutations/module.py`,
`backend/src/apps/nest/api/internal/permissions.py`, and
`backend/src/apps/owasp/api/internal/mutations/snapshot_subscription.py`.

### Standard Async Mutation

- Replace `IsAuthenticated` with `IsAuthenticatedAsync`.
- Replace `info.context.request.user` with `await info.context.request.auser()`.
- Convert ORM calls to `aget`, `afirst`, `acreate`, `aget_or_create`,
  `asave`, `adelete`, `aexists`, and M2M `aadd` / `aremove` / `aset`.
- Convert private mutation-only helpers (e.g., `resolve_mentors_from_logins`)
  to `async def`.

### Preserving Required Multi-Write Atomicity

When a mutation relies on `transaction.atomic()` rollback across multiple
writes or model validation (such as `create()` + `set_m2m_fields()` +
`clean()` + `validate_unique_setup()`), wrap the atomic block in a synchronous
helper and invoke it with `sync_to_async`. Keep
`@validate_pydantic_input(SnapshotSubscriptionResult)` on the resolver so
`input_data.validated_data` is populated before the resolver runs (it is
defined in `snapshot_subscription.py` and imported by other mutation modules),
and ensure the decorator supports `async def` resolvers (see below):

```python
from apps.owasp.api.internal.mutations.snapshot_subscription import validate_pydantic_input


@transaction.atomic
def _create_subscription_atomic(user, validated, fields):
    subscription = SnapshotSubscription.create(
        user=user,
        frequency=validated.frequency,
        name=validated.name,
        **fields,
    )
    subscription.set_m2m_fields(
        project_ids=validated.project_ids,
        chapter_ids=validated.chapter_ids,
        committee_ids=validated.committee_ids,
    )
    subscription.clean()
    subscription.validate_unique_setup()
    return subscription


@strawberry.mutation(permission_classes=[IsAuthenticatedAsync])
@validate_pydantic_input(SnapshotSubscriptionResult)
async def create_snapshot_subscription(
    self,
    info: Info,
    input_data: CreateSnapshotSubscriptionInput,
) -> SnapshotSubscriptionResult:
    """Create a new snapshot subscription for the logged-in user."""
    user = await info.context.request.auser()
    validated = input_data.validated_data  # type: ignore[attr-defined]
    fields = {
        "include_chapters": validated.include_chapters,
        "include_events": validated.include_events,
        "include_issues": validated.include_issues,
        "include_posts": validated.include_posts,
        "include_projects": validated.include_projects,
        "include_pull_requests": validated.include_pull_requests,
        "include_releases": validated.include_releases,
        "include_users": validated.include_users,
    }
    try:
        subscription = await sync_to_async(_create_subscription_atomic)(user, validated, fields)
    except ValidationError as e:
        return SnapshotSubscriptionResult(ok=False, code="VALIDATION_ERROR", message=e.message)

    return SnapshotSubscriptionResult(
        ok=True,
        code="SUCCESS",
        message="Subscription created successfully.",
        subscription=subscription,
    )
```

### Async-Compatible Custom Decorators (`validate_pydantic_input`)

When converting a mutation wrapped by a custom synchronous decorator such as
`validate_pydantic_input`, branch on `inspect.iscoroutinefunction(func)` so
async resolvers keep an `async def` wrapper (preserving Strawberry's `is_async`
detection and making `await` consistent on both validation errors and success)
while sync callers remain supported:

```python
import functools
import inspect


def validate_pydantic_input(result_type):
    """Validate pydantic input and return field errors on failure."""

    def _validate(args, kwargs):
        input_data = kwargs.get("input_data") or next(
            (a for a in args if hasattr(a, "to_pydantic")), None
        )
        if input_data is not None and hasattr(input_data, "to_pydantic"):
            try:
                input_data.validated_data = input_data.to_pydantic()
            except pydantic.ValidationError as exc:
                field_errors = [
                    FieldError(
                        field=".".join(str(loc) for loc in error["loc"]),
                        messages=[error["msg"]],
                    )
                    for error in exc.errors()
                ]
                return result_type(
                    ok=False,
                    code="VALIDATION_ERROR",
                    message=field_errors[0].messages[0] if field_errors else "Validation failed.",
                    field_errors=field_errors,
                )
        return None

    def decorator(func):
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                if (error_result := _validate(args, kwargs)) is not None:
                    return error_result
                return await func(*args, **kwargs)

            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            if (error_result := _validate(args, kwargs)) is not None:
                return error_result
            return func(*args, **kwargs)

        return sync_wrapper

    return decorator
```

## 5. Unit Test Conversion Patterns

Sources: `backend/tests/unit/apps/mentorship/api/internal/nodes/api_internal_module_test.py`
and `backend/tests/unit/apps/github/api/internal/queries/organization_test.py`.

### Mocking `auser`, `aget`, `afirst`, `acount`, and `aexists`

```python
def _make_info(user):
    info = MagicMock()
    info.context.request.auser = AsyncMock(return_value=user)
    return info


@patch("apps.github.models.organization.Organization.objects.aget", new_callable=AsyncMock)
@pytest.mark.asyncio
async def test_organization_found(self, mock_aget, mock_organization):
    mock_aget.return_value = mock_organization

    result = await OrganizationQuery().organization(login="owasp")

    assert result == mock_organization
    mock_aget.assert_awaited_once_with(is_owasp_related_organization=True, login="owasp")
```

### Mocking Async Queryset Iteration (`async for`)

```python
@pytest.mark.asyncio
async def test_available_labels(self, mock_module_node):
    async def _labels_async_iter():
        yield "label1"
        yield "label2"

    with patch("apps.github.models.Label.objects") as mock_label_objects:
        label_chain = mock_label_objects.filter.return_value.values_list.return_value
        label_chain.distinct.return_value = _labels_async_iter()

        labels = await mock_module_node.mock_available_labels()
        assert labels == ["label1", "label2"]


@pytest.mark.asyncio
async def test_empty_async_queryset(self, mock_module_node):
    async def _empty_async_iter():
        if False:
            yield

    mock_module_node.issues.filter.return_value.values_list.return_value = _empty_async_iter()
    users = await mock_module_node.mock_interested_users(issue_id=GlobalID("IssueNode", "789"))
    assert users == []
```
