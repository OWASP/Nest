"""OWASP program GraphQL queries."""

import logging

import strawberry
import strawberry_django
from asgiref.sync import sync_to_async
from django.db.models import Q

from apps.common.utils import normalize_limit
from apps.mentorship.api.internal.graphql_errors import (
    ManagementProgramAccessDeniedError,
)
from apps.mentorship.api.internal.nodes.program import PaginatedPrograms, ProgramNode
from apps.mentorship.models.program import Program
from apps.mentorship.models.program_admin import ProgramAdmin
from apps.nest.api.internal.permissions import IsAuthenticatedAsync

PAGE_SIZE = 25
MAX_LIMIT = 1000
logger = logging.getLogger(__name__)


@strawberry.type
class ProgramQuery:
    """Program queries."""

    @strawberry_django.field
    async def get_program(self, info: strawberry.Info, program_key: str) -> ProgramNode | None:
        """Get a program by Key."""
        try:
            program = await Program.objects.aget(key=program_key)
        except Program.DoesNotExist:
            msg = f"Program with key '{program_key}' not found."
            logger.warning(msg, exc_info=True)
            return None

        if program.status != Program.ProgramStatus.PUBLISHED and not await sync_to_async(
            program.user_has_access
        )(info.context.request.user):
            return None

        return program

    @strawberry_django.field(name="managementProgram", permission_classes=[IsAuthenticatedAsync])
    async def get_management_program(
        self, info: strawberry.Info, program_key: str
    ) -> ProgramNode | None:
        """Return program details for admins, mentors, or mentees.

        Sets ``user_role`` so the client can tailor the view without probing for
        access-denied errors.
        """
        user = await info.context.request.auser()
        try:
            program = await Program.objects.prefetch_related(
                "admins__github_user", "admins__nest_user"
            ).aget(key=program_key)
        except Program.DoesNotExist:
            msg = f"Program with key '{program_key}' not found."
            logger.warning(msg, exc_info=True)
            return None

        role = await sync_to_async(program.get_user_role)(user)
        if role is None:
            raise ManagementProgramAccessDeniedError()  # noqa: RSE102

        program.user_role = role
        return program

    @strawberry_django.field(permission_classes=[IsAuthenticatedAsync])
    async def my_programs(
        self,
        info: strawberry.Info,
        search: str = "",
        page: int = 1,
        limit: int = 24,
    ) -> PaginatedPrograms:
        """Get paginated programs where the current user is admin, mentor, or mentee."""
        user = await info.context.request.auser()
        github_user = await sync_to_async(getattr)(user, "github_user", None)  # type: ignore[call-arg]

        admin_q = Q(admin__nest_user=user)
        mentor_q = Q(modules__mentors__nest_user=user)
        mentee_q = Q(modules__menteemodule__mentee__nest_user=user)
        if github_user is not None:
            admin_q |= Q(admin__github_user=github_user)
            mentor_q |= Q(modules__mentors__github_user=github_user)
            mentee_q |= Q(modules__menteemodule__mentee__github_user=github_user)

        admin_program_ids = ProgramAdmin.objects.filter(admin_q).values_list(
            "program_id", flat=True
        )

        query = Q(id__in=admin_program_ids) | mentor_q | mentee_q

        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            normalized_limit = PAGE_SIZE

        queryset = (
            Program.objects.prefetch_related(
                "admins__github_user",
                "admins__nest_user",
                "modules__mentors__github_user",
                "modules__mentors__nest_user",
            )
            .filter(query)
            .distinct()
        )

        if search:
            queryset = queryset.filter(name__icontains=search)

        total_count = await queryset.acount()
        total_pages = max(1, (total_count + normalized_limit - 1) // normalized_limit)
        page = max(1, min(page, total_pages))
        offset = (page - 1) * normalized_limit

        paginated_programs: list[Program] = await sync_to_async(list)(
            queryset.order_by("-nest_created_at")[offset : offset + normalized_limit]
        )  # type: ignore[call-arg]

        page_ids = [program.id for program in paginated_programs]
        admin_ids: set[int] = await sync_to_async(set)(
            ProgramAdmin.objects.filter(admin_q, program_id__in=page_ids).values_list(
                "program_id", flat=True
            )
        )  # type: ignore[call-arg]
        mentor_ids: set[int] = await sync_to_async(set)(
            Program.objects.filter(mentor_q, id__in=page_ids).values_list("id", flat=True)
        )  # type: ignore[call-arg]

        results = []
        for program in paginated_programs:
            if program.id in admin_ids:
                program.user_role = "admin"
            elif program.id in mentor_ids:
                program.user_role = "mentor"
            else:
                program.user_role = "mentee"
            results.append(program)

        return PaginatedPrograms(
            current_page=page,
            programs=results,  # type: ignore[arg-type]
            total_pages=total_pages,
        )
