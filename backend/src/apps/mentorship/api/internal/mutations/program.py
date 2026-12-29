"""Mentorship Program GraphQL Mutations."""

import logging

import strawberry
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import IntegrityError
from django.utils import timezone
from graphql import GraphQLError

from apps.github.models import User as GithubUser
from apps.mentorship.api.internal.nodes.enum import ProgramStatusEnum
from apps.mentorship.api.internal.nodes.program import (
    CreateProgramInput,
    ProgramNode,
    UpdateProgramInput,
    UpdateProgramStatusInput,
)
from apps.mentorship.models import Admin, Program
from apps.mentorship.models.program_admin import ProgramAdmin
from apps.nest.api.internal.permissions import IsAuthenticatedAsync

logger = logging.getLogger(__name__)


async def resolve_admins_from_logins(logins: list[str]) -> set:
    """Resolve a list of GitHub logins to a set of Admin objects."""
    admins = set()
    user_model = get_user_model()
    for login in logins:
        try:
            github_user = await GithubUser.objects.aget(login__iexact=login.lower())
            admin, _ = await Admin.objects.aget_or_create(github_user=github_user)
            if not await sync_to_async(lambda admin=admin: admin.nest_user)():
                try:
                    nest_user = await user_model.objects.aget(github_user=github_user)
                    admin.nest_user = nest_user
                    await admin.asave(update_fields=["nest_user"])
                except user_model.DoesNotExist:
                    logger.info(
                        "No Nest user found for GitHub user '%s'; leaving admin.nest_user unset.",
                        github_user.login,
                    )
            admins.add(admin)
        except GithubUser.DoesNotExist as e:
            msg = f"GitHub user '{login}' not found."
            logger.warning(msg, exc_info=True)
            raise GraphQLError(
                msg,
                extensions={"code": "VALIDATION_ERROR", "field": "adminLogins"},
            ) from e

    return admins


def _handle_program_save_integrity_error(exc: IntegrityError) -> None:
    """Translate program save IntegrityError to GraphQLError for known constraints.

    Program ``key`` is derived from ``name`` on save, so name and key uniqueness
    violations both map to validation on the ``name`` input.

    Maps unrecognized integrity failures to a generic validation error.
    """
    db_exc = exc.__cause__ or exc
    error_message = str(db_exc)

    if (
        "mentorship_programs_name_key" in error_message
        or "mentorship_programs_key_key" in error_message
    ):
        msg = "A program with this name already exists."
        field = "name"
    else:
        logger.error("Unhandled integrity error while saving program.", exc_info=exc)
        msg = "Invalid input."
        raise GraphQLError(
            msg,
            extensions={"code": "VALIDATION_ERROR"},
        ) from exc

    raise GraphQLError(
        msg,
        extensions={"code": "VALIDATION_ERROR", "field": field},
    ) from exc


@strawberry.type
class ProgramMutation:
    """GraphQL mutations related to program."""

    @strawberry.mutation(permission_classes=[IsAuthenticatedAsync])
    async def create_program(
        self, info: strawberry.Info, input_data: CreateProgramInput
    ) -> ProgramNode:
        """Create a new mentorship program."""
        user = await info.context.request.auser()

        github_user = await sync_to_async(lambda: user.github_user)()
        if not github_user or not await sync_to_async(lambda: github_user.is_project_leader)():
            msg = "You must be a project leader to create a program."
            logger.warning(
                "Permission denied for user '%s' to create program '%s'.",
                user.username,
                input_data.name,
            )
            raise PermissionDenied(msg)

        if input_data.ended_at <= input_data.started_at:
            msg = "End date must be after start date."
            logger.warning(
                "Validation error for user '%s' creating program '%s': %s",
                user.username,
                input_data.name,
                msg,
            )
            raise ValidationError(msg)

        if input_data.mentees_limit < 0:
            msg = "Mentees limit cannot be negative."
            logger.warning(
                "Validation error for user '%s' creating program '%s': %s",
                user.username,
                input_data.name,
                msg,
            )
            raise ValidationError(msg)

        try:
            program = await Program.objects.acreate(
                name=input_data.name,
                description=input_data.description,
                mentees_limit=input_data.mentees_limit,
                started_at=input_data.started_at,
                ended_at=input_data.ended_at,
                domains=input_data.domains,
                tags=input_data.tags,
                status=ProgramStatusEnum.DRAFT.value,
            )
        except IntegrityError as e:
            _handle_program_save_integrity_error(e)

        admin, _ = await Admin.objects.aget_or_create(github_user=github_user)
        if not await sync_to_async(lambda: admin.nest_user)():
            admin.nest_user = user
            await admin.asave(update_fields=["nest_user"])
        await ProgramAdmin.objects.acreate(
            program=program, admin=admin, role=ProgramAdmin.AdminRole.OWNER
        )

        logger.info(
            "User '%s' successfully created program '%s' (ID: %s).",
            user.username,
            program.name,
            program.id,
        )

        return program

    @strawberry.mutation(permission_classes=[IsAuthenticatedAsync])
    async def update_program(
        self, info: strawberry.Info, input_data: UpdateProgramInput
    ) -> ProgramNode:
        """Update an existing mentorship program. Only admins can update."""
        user = await info.context.request.auser()

        try:
            program = await Program.objects.aget(key=input_data.key)
        except Program.DoesNotExist as err:
            msg = f"Program with key '{input_data.key}' not found."
            logger.warning(msg, exc_info=True)
            raise ObjectDoesNotExist(msg) from err

        if not await sync_to_async(program.has_admin)(user):
            msg = "You must be an admin of this program to update it."
            logger.warning(
                "Permission denied for user '%s' to update program '%s'.",
                user.username,
                program.key,
            )
            raise PermissionDenied(msg)

        started_at = input_data.started_at
        if started_at is not None and timezone.is_naive(started_at):
            started_at = timezone.make_aware(started_at)
        ended_at = input_data.ended_at
        if ended_at is not None and timezone.is_naive(ended_at):
            ended_at = timezone.make_aware(ended_at)

        if started_at is not None or ended_at is not None:
            effective_started_at = started_at if started_at is not None else program.started_at
            effective_ended_at = ended_at if ended_at is not None else program.ended_at
            if (
                effective_started_at is not None
                and effective_ended_at is not None
                and effective_ended_at <= effective_started_at
            ):
                msg = "End date must be after start date."
                logger.warning("Validation error updating program '%s': %s", program.key, msg)
                raise ValidationError(msg)

        if input_data.mentees_limit is not None and input_data.mentees_limit < 0:
            msg = "Mentees limit cannot be negative."
            logger.warning("Validation error updating program '%s': %s", program.key, msg)
            raise ValidationError(msg)

        field_mapping = {
            "name": input_data.name,
            "description": input_data.description,
            "mentees_limit": input_data.mentees_limit,
            "started_at": started_at,
            "ended_at": ended_at,
            "domains": input_data.domains,
            "tags": input_data.tags,
        }

        for field, value in field_mapping.items():
            if value is not None:
                setattr(program, field, value)

        if input_data.status is not None:
            program.status = input_data.status.value

        resolved_admins = None
        if input_data.admin_logins is not None:
            resolved_admins = await resolve_admins_from_logins(input_data.admin_logins)
            if not resolved_admins:
                msg = "A mentorship program must retain at least one administrator."
                logger.warning("Validation error updating program '%s': %s", program.key, msg)
                raise GraphQLError(
                    msg,
                    extensions={"code": "VALIDATION_ERROR", "field": "adminLogins"},
                )

        try:
            await program.asave()
        except IntegrityError as e:
            _handle_program_save_integrity_error(e)

        if resolved_admins is not None:
            await program.admins.aset(resolved_admins)

        return program

    @strawberry.mutation(permission_classes=[IsAuthenticatedAsync])
    async def update_program_status(
        self, info: strawberry.Info, input_data: UpdateProgramStatusInput
    ) -> ProgramNode:
        """Update only the status of a program."""
        user = await info.context.request.auser()

        try:
            program = await Program.objects.aget(key=input_data.key)
        except Program.DoesNotExist as e:
            msg = f"Program with key '{input_data.key}' not found."
            raise ObjectDoesNotExist(msg) from e

        if not await sync_to_async(program.has_admin)(user):
            raise PermissionDenied

        program.status = input_data.status.value
        await program.asave()

        logger.info("Updated status of program '%s' to '%s'", program.key, program.status)

        return program
