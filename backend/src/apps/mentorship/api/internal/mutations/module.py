"""GraphQL mutations for mentorship modules in the mentorship app."""

import logging
from datetime import datetime

import strawberry
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.db.utils import IntegrityError
from django.utils import timezone
from graphql import GraphQLError
from strawberry.relay import GlobalID

from apps.common.utils import slugify
from apps.github.models import User as GithubUser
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
MODULE_NOT_FOUND_MSG = "Module not found."
NOT_MENTOR_ASSIGN_MSG = "Only mentors of this module can assign issues."
NOT_MENTOR_CLEAR_DEADLINE_MSG = "Only mentors of this module can clear deadlines."
NOT_MENTOR_SET_DEADLINE_MSG = "Only mentors of this module can set deadlines."
NOT_MENTOR_UNASSIGN_MSG = "Only mentors of this module can unassign issues."
NOT_MENTEE_ASSIGNEE_SET_DEADLINE_MSG = "You can only set deadlines for issues assigned to you."
SHARED_ISSUE_MENTEE_SET_DEADLINE_MSG = (
    "Deadlines on issues with multiple assignees can only be set by a mentor or program admin."
)

KEY_MAX_LENGTH = Module.key.field.max_length
NAME_MAX_LENGTH = Module.name.field.max_length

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
            raise ValueError(msg) from e

    return mentors


def _validate_module_dates(started_at, ended_at, program_started_at, program_ended_at) -> tuple:
    """Validate and normalize module start/end dates against program constraints."""
    if started_at is None or ended_at is None:
        msg = "Both start and end dates are required."
        raise ValidationError(message=msg)

    if timezone.is_naive(started_at):
        started_at = timezone.make_aware(started_at)
    if timezone.is_naive(ended_at):
        ended_at = timezone.make_aware(ended_at)

    if ended_at <= started_at:
        msg = "End date must be after start date."
        raise ValidationError(message=msg)

    if started_at < program_started_at:
        msg = "Module start date cannot be before program start date."
        raise ValidationError(message=msg)

    if ended_at > program_ended_at:
        msg = "Module end date cannot be after program end date."
        raise ValidationError(message=msg)

    return started_at, ended_at


def _module_key_conflict_message(key: str = "") -> str:
    """Build a clear validation message when a module name collides on key."""
    if key:
        return (
            f"This name produces the key '{key}', which is already in use by another module "
            "in this program. Please choose a different name."
        )
    return (
        "This name produces a key that is already in use by another module in this program. "
        "Please choose a different name."
    )


def _validate_module_name_uniqueness(
    program: Program, name: str, *, exclude_pk: int | None = None
) -> str:
    """Validate that a module name produces a unique, non-empty key within its program."""
    if len(name) > NAME_MAX_LENGTH:
        msg = "Module name is too long. Please use a shorter name."
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})

    key = slugify(name)
    if not key:
        msg = (
            "Module name produces an empty key. "
            "Try adding an A-Z letter or a 0-9 digit, for example."
        )
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})
    if len(key) > KEY_MAX_LENGTH:
        msg = "Module name produces a key that is too long. Please use a shorter name."
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})

    queryset = Module.objects.filter(Q(name=name) | Q(key=key), program=program)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)

    conflicting_name = queryset.values_list("name", flat=True).first()
    if conflicting_name is not None:
        msg = (
            "This module name already exists in this program."
            if conflicting_name == name
            else _module_key_conflict_message(key)
        )
        raise GraphQLError(msg, extensions={"code": "VALIDATION_ERROR", "field": "name"})

    return key


def _handle_module_save_integrity_error(exc: IntegrityError, *, key: str = "") -> None:
    """Translate module save IntegrityError to GraphQLError for known constraints."""
    db_exc = exc.__cause__ or exc
    error_message = str(db_exc)
    if "unique_module_key_in_program" in error_message or (
        "mentorship_modules.program_id" in error_message
        and "mentorship_modules.key" in error_message
    ):
        msg = _module_key_conflict_message(key)
        raise GraphQLError(
            msg,
            extensions={"code": "VALIDATION_ERROR", "field": "name"},
        ) from exc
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
            project = Project.objects.get(id=input_data.project_id)
        except (Program.DoesNotExist, Project.DoesNotExist) as e:
            msg = f"{e.__class__.__name__} matching query does not exist."
            raise ObjectDoesNotExist(msg) from e

        if not program.has_admin(user):
            raise PermissionDenied

        started_at, ended_at = _validate_module_dates(
            input_data.started_at,
            input_data.ended_at,
            program.started_at,
            program.ended_at,
        )

        module_key = _validate_module_name_uniqueness(program, input_data.name)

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
            _handle_module_save_integrity_error(e, key=module_key)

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise PermissionDenied(NOT_MENTOR_ASSIGN_MSG)

        gh_user = GithubUser.objects.filter(login=user_login).first()
        if gh_user is None:
            raise ObjectDoesNotExist(ASSIGNEE_NOT_FOUND_MSG)

        issue = module.issues.filter(pk=get_issue_pk(issue_id)).first()
        if issue is None:
            raise ObjectDoesNotExist(ISSUE_NOT_FOUND_MSG)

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise PermissionDenied(NOT_MENTOR_UNASSIGN_MSG)

        gh_user = GithubUser.objects.filter(login=user_login).first()
        if gh_user is None:
            raise ObjectDoesNotExist(ASSIGNEE_NOT_FOUND_MSG)

        issue = module.issues.filter(pk=get_issue_pk(issue_id)).first()
        if issue is None:
            msg = "Issue not found in this module."
            raise ObjectDoesNotExist(msg)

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG)

        is_admin = module.program and module.program.has_admin(user)
        is_mentor = module.has_mentor(user)
        is_mentee = module.has_mentee(user)

        if (
            not is_admin
            and not is_mentor
            and not (is_mentee and module.mentee_can_manage_deadlines)
        ):
            raise PermissionDenied(NOT_MENTOR_SET_DEADLINE_MSG)

        issue = (
            module.issues.select_related("repository")
            .prefetch_related("assignees")
            .filter(pk=get_issue_pk(issue_id))
            .first()
        )
        if issue is None:
            raise ObjectDoesNotExist(ISSUE_NOT_FOUND_MSG)

        assignees = issue.assignees.all()
        if not assignees.exists():
            raise ValidationError(message="Cannot set deadline: issue has no assignees.")

        if is_mentee and not is_mentor and not is_admin:
            github_user = getattr(user, "github_user", None)
            # Check membership and count against the same loaded assignee list that the
            # loop below updates, so a concurrent assignment can't split the two reads.
            assignee_ids = {assignee.id for assignee in assignees}
            if github_user is None or github_user.id not in assignee_ids:
                raise PermissionDenied(NOT_MENTEE_ASSIGNEE_SET_DEADLINE_MSG)
            # Mentees may only manage deadlines on issues assigned solely to them.
            if len(assignee_ids) > 1:
                raise PermissionDenied(SHARED_ISSUE_MENTEE_SET_DEADLINE_MSG)

        normalized_deadline = deadline_at
        if timezone.is_naive(normalized_deadline):
            normalized_deadline = timezone.make_aware(normalized_deadline)

        if not module.started_at.date() <= normalized_deadline.date() <= module.ended_at.date():
            raise ValidationError(message=DEADLINE_OUT_OF_RANGE_MSG)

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG)

        if not module.has_mentor(user):
            raise PermissionDenied(NOT_MENTOR_CLEAR_DEADLINE_MSG)

        issue = (
            module.issues.select_related("repository")
            .prefetch_related("assignees")
            .filter(pk=get_issue_pk(issue_id))
            .first()
        )
        if issue is None:
            raise ObjectDoesNotExist(ISSUE_NOT_FOUND_MSG)

        assignees = issue.assignees.all()
        if not assignees.exists():
            raise ValidationError(message="Cannot clear deadline: issue has no assignees.")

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG) from e

        if not module.program.has_admin(user) and not module.has_mentor(user):
            msg = "Only admins of the program or mentors of this module can edit modules."
            raise PermissionDenied(msg)

        started_at, ended_at = _validate_module_dates(
            input_data.started_at,
            input_data.ended_at,
            module.program.started_at,
            module.program.ended_at,
        )

        old_experience_level = module.experience_level
        original_name = module.name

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

        try:
            module.project = Project.objects.get(id=input_data.project_id)
        except Project.DoesNotExist as err:
            msg = f"Project with id '{input_data.project_id}' not found."
            logger.warning(msg, exc_info=True)
            raise ObjectDoesNotExist(msg) from err

        if module.name != original_name:
            module_key = _validate_module_name_uniqueness(
                module.program, input_data.name, exclude_pk=module.pk
            )
        else:
            module_key = slugify(module.name)

        if input_data.mentor_logins is not None:
            mentors_to_set = resolve_mentors_from_logins(input_data.mentor_logins)
            module.mentors.set(mentors_to_set)

        try:
            with transaction.atomic():
                module.save()
        except IntegrityError as e:
            _handle_module_save_integrity_error(e, key=module_key)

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
            raise ObjectDoesNotExist(MODULE_NOT_FOUND_MSG) from e

        if not module.program.has_admin(user):
            msg = "Only program admins can delete modules."
            raise PermissionDenied(msg)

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
            raise ObjectDoesNotExist(msg) from e

        if not program.has_admin(user):
            raise PermissionDenied

        if len(set(input_data.module_keys)) != len(input_data.module_keys):
            msg = "Duplicate module keys are not allowed."
            raise ValidationError(msg)

        modules_query = Module.objects.filter(program=program, key__in=input_data.module_keys)

        if modules_query.count() != len(input_data.module_keys):
            msg = "Provided module keys do not match the program's modules."
            raise ValidationError(msg)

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
