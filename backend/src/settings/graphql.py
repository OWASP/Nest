"""GraphQL schema."""

from collections.abc import Callable

import strawberry
from django.conf import settings
from strawberry.extensions import DisableIntrospection, QueryDepthLimiter, SchemaExtension
from strawberry.types.execution import ExecutionContext
from strawberry_django.optimizer import DjangoOptimizerExtension

from apps.api.internal.mutations import ApiMutations
from apps.api.internal.queries import ApiKeyQueries
from apps.github.api.internal.queries import GithubQuery
from apps.mentorship.api.internal.mutations import (
    ModuleMutation,
    ProgramMutation,
)
from apps.mentorship.api.internal.queries import (
    MentorshipQuery,
    ModuleQuery,
    ProgramQuery,
)
from apps.nest.api.internal.mutations import NestMutations
from apps.owasp.api.internal.mutations import CertificateMutation, OwaspMutations
from apps.owasp.api.internal.queries import OwaspQuery


@strawberry.type
class Mutation(
    ApiMutations,
    CertificateMutation,
    ModuleMutation,
    NestMutations,
    OwaspMutations,
    ProgramMutation,
):
    """Schema mutations."""


@strawberry.type
class Query(
    ApiKeyQueries,
    GithubQuery,
    MentorshipQuery,
    ModuleQuery,
    OwaspQuery,
    ProgramQuery,
):
    """Schema queries."""


class NestQueryDepthLimiter(QueryDepthLimiter):
    """Query depth limiter configured for the Nest schema."""

    def __init__(self, execution_context: ExecutionContext | None = None) -> None:
        """Initialize with the Nest schema max query depth."""
        super().__init__(max_depth=5)
        if execution_context is not None:
            self.execution_context = execution_context


extensions: list[type[SchemaExtension] | Callable[..., SchemaExtension]] = [
    NestQueryDepthLimiter,
    DjangoOptimizerExtension,
]

if not settings.DEBUG and not settings.IS_FUZZ_ENVIRONMENT:
    extensions.append(lambda **_kwargs: DisableIntrospection())

schema = strawberry.Schema(extensions=extensions, mutation=Mutation, query=Query)
