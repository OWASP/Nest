"""GraphQL mutations for mentorship modules in the mentorship app."""

import logging
from datetime import datetime

import strawberry
from django.db import transaction
from django.db.utils import IntegrityError
from django.utils import timezone
from strawberry.relay import GlobalID

from apps.common.utils import slugify
from apps.github.models import User as GithubUser
from apps.mentorship.api.internal.graphql_errors import (
    MentorshipNotFoundError,
    MentorshipPermissionDeniedError,
    MentorshipValidationError,
)
from apps.mentorship.api.internal.nodes.module import (
    CreateModuleInput,
    ModuleNode,
    ReorderModulesInput,
    UpdateModuleInput,
)
from apps.mentorship.api.internal.utils import get_issue_pk
from apps.mentorship.models import Mentor, Module, Program
from apps.mentorship.models.issue_user_interest import IssueUserInterest
from apps.mentorship.models.task import Task
from apps.nest.api.internal.permissions import IsAuthenticated
from apps.owasp.models import Project

ASSIGNEE_NOT_FOUND_MSG = "Assignee not found."
DEADLINE_OUT_OF_RANGE_MSG = "Deadline must be within the module's start and end dates."
ISSUE_NOT_FOUND_MSG = "Issue not found in this module."
MAX_MODULE_NAME_LENGTH = 200
MODULE_NOT_FOUND_MSG = "Module not found."
NOT_MENTOR_ASSIGN_MSG = "Only mentors of this module can assign issues."
NOT_MENTOR_CLEAR_DEADLINE_MSG = "Only mentors of this module can clear deadlines."
NOT_MENTOR_SET_DEADLINE_MSG = "Only mentors of this module can set deadlines."
NOT_MENTOR_UNASSIGN_MSG = "Only mentors of this module can unassign issues."
NOT_MENTEE_ASSIGNEE_SET_DEADLINE_MSG = "You can only set deadlines for issues assigned to you."
SHARED_ISSUE_MENTEE_SET_DEADLINE_MSG = (
    "Deadlines on issues with multiple assignees can only be set by a mentor or program admin."
)

logger = logging.getLogger(__name__)


def resolve_mentors_from_logins(logins: list[str]) -> set[Mentor]:
    """Resolve a list of GitHub logins to a set of Mentor objects."""
    mentors = set()
    for login in logins:
        try:
            github_user = GithubUser.objects.get(login__iexact=login.lower())
            mentor, _ = Mentor.objects.get_or_create(github_user=github_user)
            mentors.add(mentor)
        except GithubUser.DoesNotExist as e:
            msg = f"GitHub user '{login}' not found."
            logger.warning(msg, exc_info=True)
            raise MentorshipValidationError(msg, field="mentorLogins") from e

    return mentors


def _validate_module_name(name: str) -> None:
    """Validate that a module name and derived key fit within database length limits.

    Args:
        name (str): The module name to validate.

    Raises:
        MentorshipValidationError: If the module name or derived slug exceeds
            200 characters.

    """
    if len(name) > MAX_MODULE_NAME_LENGTH:
        msg = f"Module name must be {MAX_MODULE_NAME_LENGTH} characters or less."
        raise MentorshipValidationError(msg, field="name")

    if len(slugify(name)) > MAX_MODULE_NAME_LENGTH:
        msg = f"Module name slug must be {MAX_MODULE_NAME_LENGTH} characters or less."
        raise MentorshipValidationError(msg, field="name")


def _validate_module_dates(started_at, ended_at, program_started_at, program_ended_at) -> tuple:
    """Validate and normalize module start/end dates against program constraints."""
    if started_at is None or ended_at is None:
        msg = "Both start and end dates are required."
        field = "startedAt" if started_at is None else "endedAt"
        raise MentorshipValidationError(msg, field=field)

    if timezone.is_naive(started_at):
        started_at = timezone.make_aware(started_at)
    if timezone.is_naive(ended_at):
        ended_at = timezone.make_aware(ended_at)

    if ended_at <= started_at:
        msg = "End date must be after start date."
        raise MentorshipValidationError(msg, field="endedAt")

    if started_at < program_started_at:
        msg = "Module start date cannot be before program start date."
        raise MentorshipValidationError(msg, field="startedAt")

    if ended_at > program_ended_at:
        msg = "Module end date cannot be after program end date."
        raise MentorshipValidationError(msg, field="endedAt")

    return started_at, ended_at


def _get_project(project_id: strawberry.ID) -> Project:
    """Return the project matching the given ID.

    Args:
        project_id (strawberry.ID): The project identifier.

    Returns:
        Project: The matching project instance.

    Raises:
        MentorshipValidationError: If the project ID is invalid.
        MentorshipNotFoundError: If no project with the given ID exists.

    """
    try:
        return Project.objects.get(id=project_id)
    except ValueError as err:
        msg = f"Invalid project id '{project_id}'."
        raise MentorshipValidationError(msg, field="projectId") from err
    except Project.DoesNotExist as err:
        msg = f"Project with id '{project_id}' not found."
        logger.warning(msg, exc_info=True)
        raise MentorshipNotFoundError(msg, field="projectId") from err


def _handle_module_save_integrity_error(exc: IntegrityError) -> None:
    """Translate module save IntegrityError to GraphQLError for known constraints."""
    error_message = str(exc)
    if "unique_module_key_in_program" in error_message:
        msg = "This module name already exists in this program."
        raise MentorshipValidationError(msg, field="name") from exc
    raise exc


@strawberry.type
class ModuleMutation:
    """GraphQL mutations related to the mentorship Module model."""

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def create_module(self, info: strawberry.Info, input_data: CreateModuleInput) -> ModuleNode:
        """Create a new mentorship module. User must be an admin of the program."""
        user = info.context.request.user

        try:
            program = Program.objects.get(key=input_data.program_key)
        except Program.DoesNotExist as e:
            msg = f"Program with key '{input_data.program_key}' not found."
            raise MentorshipNotFoundError(msg) from e

        project = _get_project(input_data.project_id)

        if not program.has_admin(user):
            msg = "You must be an admin of the program to create a module."
            raise MentorshipPermissionDeniedError(msg)

        _validate_module_name(input_data.name)

        started_at, ended_at = _validate_module_dates(
            input_data.started_at,
            input_data.ended_at,
            program.started_at,
            program.ended_at,
        )

        try:
            with transaction.atomic():
                module = Module.objects.create(
                    name=input_data.name,
                    description=input_data.description,
                    experience_level=input_data.experience_level.value,
                    started_at=started_at,
                    ended_at=ended_at,
                    domains=input_data.domains,
                    labels=input_data.labels,
                    tags=input_data.tags,
                    mentee_can_manage_deadlines=input_data.mentee_can_manage_deadlines,
                    program=program,
                    project=project,
                )
        except IntegrityError as e:
            _handle_module_save_integrity_error(e)

        if module.experience_level not in program.experience_levels:
            program.experience_levels.append(module.experience_level)
            program.save(update_fields=["experience_levels"])

        mentors_to_set = resolve_mentors_from_logins(input_data.mentor_logins or [])
        module.mentors.set(list(mentors_to_set))

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def assign_issue_to_user(
        self,
        info: strawberry.Info,
        *,
        module_key: str,
        program_key: str,
        issue_id: GlobalID,
        user_login: str,
    ) -> ModuleNode:
        """Assign an issue to a user by updating Issue.assignees within the module scope."""
        user = info.context.request.user

        module = (
            Module.objects.select_related("program")
            .filter(key=module_key, program__key=program_key)
            .first()
        )
        if module is None:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise MentorshipPermissionDeniedError(NOT_MENTOR_ASSIGN_MSG)

        gh_user = GithubUser.objects.filter(login=user_login).first()
        if gh_user is None:
            raise MentorshipNotFoundError(ASSIGNEE_NOT_FOUND_MSG)

        issue = module.issues.filter(pk=get_issue_pk(issue_id)).first()
        if issue is None:
            raise MentorshipNotFoundError(ISSUE_NOT_FOUND_MSG)

        issue.assignees.add(gh_user)

        IssueUserInterest.objects.filter(module=module, issue_id=issue.id, user=gh_user).delete()

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def unassign_issue_from_user(
        self,
        info: strawberry.Info,
        *,
        module_key: str,
        program_key: str,
        issue_id: GlobalID,
        user_login: str,
    ) -> ModuleNode:
        """Unassign an issue from a user by updating Issue.assignees within the module scope."""
        user = info.context.request.user

        module = (
            Module.objects.select_related("program")
            .filter(key=module_key, program__key=program_key)
            .first()
        )
        if module is None:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise MentorshipPermissionDeniedError(NOT_MENTOR_UNASSIGN_MSG)

        gh_user = GithubUser.objects.filter(login=user_login).first()
        if gh_user is None:
            raise MentorshipNotFoundError(ASSIGNEE_NOT_FOUND_MSG)

        issue = module.issues.filter(pk=get_issue_pk(issue_id)).first()
        if issue is None:
            raise MentorshipNotFoundError(ISSUE_NOT_FOUND_MSG)

        issue.assignees.remove(gh_user)

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def set_task_deadline(
        self,
        info: strawberry.Info,
        *,
        module_key: str,
        program_key: str,
        issue_id: GlobalID,
        deadline_at: datetime,
    ) -> ModuleNode:
        """Set a deadline for a task.

        The user must be a mentor of the module.
        """
        user = info.context.request.user

        module = (
            Module.objects.select_related("program")
            .filter(key=module_key, program__key=program_key)
            .first()
        )
        if module is None:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG)

        is_admin = module.program and module.program.has_admin(user)
        is_mentor = module.has_mentor(user)
        is_mentee = module.has_mentee(user)

        if (
            not is_admin
            and not is_mentor
            and not (is_mentee and module.mentee_can_manage_deadlines)
        ):
            raise MentorshipPermissionDeniedError(NOT_MENTOR_SET_DEADLINE_MSG)

        issue = (
            module.issues.select_related("repository")
            .prefetch_related("assignees")
            .filter(pk=get_issue_pk(issue_id))
            .first()
        )
        if issue is None:
            raise MentorshipNotFoundError(ISSUE_NOT_FOUND_MSG)

        assignees = issue.assignees.all()
        if not assignees.exists():
            msg = "Cannot set deadline: issue has no assignees."
            raise MentorshipValidationError(msg)

        if is_mentee and not is_mentor and not is_admin:
            github_user = getattr(user, "github_user", None)
            # Check membership and count against the same loaded assignee list that the
            # loop below updates, so a concurrent assignment can't split the two reads.
            assignee_ids = {assignee.id for assignee in assignees}
            if github_user is None or github_user.id not in assignee_ids:
                raise MentorshipPermissionDeniedError(NOT_MENTEE_ASSIGNEE_SET_DEADLINE_MSG)
            # Mentees may only manage deadlines on issues assigned solely to them.
            if len(assignee_ids) > 1:
                raise MentorshipPermissionDeniedError(SHARED_ISSUE_MENTEE_SET_DEADLINE_MSG)

        normalized_deadline = deadline_at
        if timezone.is_naive(normalized_deadline):
            normalized_deadline = timezone.make_aware(normalized_deadline)

        if not module.started_at.date() <= normalized_deadline.date() <= module.ended_at.date():
            raise MentorshipValidationError(DEADLINE_OUT_OF_RANGE_MSG, field="deadlineAt")

        now = timezone.now()
        tasks_to_update: list[Task] = []
        for assignee in assignees:
            task, _created = Task.objects.get_or_create(
                module=module, issue=issue, assignee=assignee
            )
            if task.assigned_at is None:
                task.assigned_at = now
            task.deadline_at = normalized_deadline
            tasks_to_update.append(task)

        Task.objects.bulk_update(tasks_to_update, ["assigned_at", "deadline_at"])

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def clear_task_deadline(
        self,
        info: strawberry.Info,
        *,
        module_key: str,
        program_key: str,
        issue_id: GlobalID,
    ) -> ModuleNode:
        """Clear the deadline for a task.

        The user must be a mentor of the module.
        """
        user = info.context.request.user

        module = (
            Module.objects.select_related("program")
            .filter(key=module_key, program__key=program_key)
            .first()
        )
        if module is None:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise MentorshipPermissionDeniedError(NOT_MENTOR_CLEAR_DEADLINE_MSG)

        issue = (
            module.issues.select_related("repository")
            .prefetch_related("assignees")
            .filter(pk=get_issue_pk(issue_id))
            .first()
        )
        if issue is None:
            raise MentorshipNotFoundError(ISSUE_NOT_FOUND_MSG)

        assignees = issue.assignees.all()
        if not assignees.exists():
            msg = "Cannot clear deadline: issue has no assignees."
            raise MentorshipValidationError(msg)

        tasks_to_update: list[Task] = []
        for assignee in assignees:
            task = Task.objects.filter(module=module, issue=issue, assignee=assignee).first()
            if task and task.deadline_at is not None:
                task.deadline_at = None
                tasks_to_update.append(task)

        if len(tasks_to_update) == 1:
            tasks_to_update[0].save(update_fields=["deadline_at"])
        elif len(tasks_to_update) > 1:
            Task.objects.bulk_update(tasks_to_update, ["deadline_at"])

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def update_module(self, info: strawberry.Info, input_data: UpdateModuleInput) -> ModuleNode:
        """Update an existing mentorship module.

        User must either be:
        - An admin of the program, or
        - A mentor explicitly assigned to this module

        Admins and module mentors can edit any field and manage mentor assignments.
        """
        user = info.context.request.user

        try:
            module = (
                Module.objects.select_related("program")
                .select_for_update()
                .get(key=input_data.key, program__key=input_data.program_key)
            )
        except Module.DoesNotExist as e:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG) from e

        if not module.program.has_admin(user) and not module.has_mentor(user):
            msg = "Only admins of the program or mentors of this module can edit modules."
            raise MentorshipPermissionDeniedError(msg)

        _validate_module_name(input_data.name)

        started_at, ended_at = _validate_module_dates(
            input_data.started_at,
            input_data.ended_at,
            module.program.started_at,
            module.program.ended_at,
        )

        old_experience_level = module.experience_level

        field_mapping = {
            "name": input_data.name,
            "description": input_data.description,
            "experience_level": input_data.experience_level.value,
            "started_at": started_at,
            "ended_at": ended_at,
            "domains": input_data.domains,
            "labels": input_data.labels,
            "tags": input_data.tags,
            **(
                {"mentee_can_manage_deadlines": input_data.mentee_can_manage_deadlines}
                if input_data.mentee_can_manage_deadlines is not None
                else {}
            ),
        }

        for field, value in field_mapping.items():
            setattr(module, field, value)

        module.project = _get_project(input_data.project_id)

        if input_data.mentor_logins is not None:
            mentors_to_set = resolve_mentors_from_logins(input_data.mentor_logins)
            module.mentors.set(mentors_to_set)

        try:
            with transaction.atomic():
                module.save()
        except IntegrityError as e:
            _handle_module_save_integrity_error(e)

        if module.experience_level not in module.program.experience_levels:
            module.program.experience_levels.append(module.experience_level)

        # Remove old experience level if no other module is using it
        if (
            old_experience_level != module.experience_level
            and old_experience_level in module.program.experience_levels
            and not Module.objects.filter(
                program=module.program, experience_level=old_experience_level
            )
            .exclude(id=module.id)
            .exists()
        ):
            module.program.experience_levels.remove(old_experience_level)

        module.program.save(update_fields=["experience_levels"])

        return module

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def delete_module(
        self,
        info: strawberry.Info,
        program_key: str,
        module_key: str,
    ) -> str:
        """Delete a mentorship module. User must be an admin of the program."""
        user = info.context.request.user

        try:
            module = Module.objects.select_related("program").get(
                key=module_key, program__key=program_key
            )
        except Module.DoesNotExist as e:
            raise MentorshipNotFoundError(MODULE_NOT_FOUND_MSG) from e

        if not module.program.has_admin(user):
            msg = "Only program admins can delete modules."
            raise MentorshipPermissionDeniedError(msg)

        program = module.program
        module_name = module.name

        experience_level_to_remove = module.experience_level
        if (
            experience_level_to_remove in program.experience_levels
            and not Module.objects.filter(
                program=program, experience_level=experience_level_to_remove
            )
            .exclude(id=module.id)
            .exists()
        ):
            program.experience_levels.remove(experience_level_to_remove)
            program.save(update_fields=["experience_levels"])

        module.delete()

        return f"Module '{module_name}' has been deleted successfully."

    @strawberry.mutation(permission_classes=[IsAuthenticated])
    @transaction.atomic
    def reorder_modules(
        self, info: strawberry.Info, input_data: ReorderModulesInput
    ) -> list[ModuleNode]:
        """Reorder modules within a program. User must be a program admin."""
        user = info.context.request.user

        try:
            program = Program.objects.get(key=input_data.program_key)
        except Program.DoesNotExist as e:
            msg = f"Program with key '{input_data.program_key}' not found."
            raise MentorshipNotFoundError(msg) from e

        if not program.has_admin(user):
            msg = "You must be an admin of this program to reorder its modules."
            raise MentorshipPermissionDeniedError(msg)

        if len(set(input_data.module_keys)) != len(input_data.module_keys):
            msg = "Duplicate module keys are not allowed."
            raise MentorshipValidationError(msg, field="moduleKeys")

        modules_query = Module.objects.filter(program=program, key__in=input_data.module_keys)

        if modules_query.count() != len(input_data.module_keys):
            msg = "Provided module keys do not match the program's modules."
            raise MentorshipValidationError(msg, field="moduleKeys")

        modules = modules_query.select_for_update()

        key_to_order = {key: idx for idx, key in enumerate(input_data.module_keys)}

        for module in modules:
            module.order = key_to_order[module.key]

        Module.objects.bulk_update(modules, ["order"])

        return (
            Module.objects.filter(program=program)
            .select_related("program", "project")
            .prefetch_related("mentors__github_user")
            .order_by("order", "started_at")
        )
