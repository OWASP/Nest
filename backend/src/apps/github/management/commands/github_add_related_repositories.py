"""A command to update OWASP entities related repositories data."""

import logging

from django.core.management.base import BaseCommand
from github.GithubException import UnknownObjectException

from apps.github.auth import get_github_client
from apps.github.common import sync_repository
from apps.github.constants import OWASP_LOGIN
from apps.github.models.organization import Organization
from apps.github.utils import get_repository_path
from apps.owasp.models.project import Project

logger: logging.Logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Command to update OWASP project related repositories."""

    help = "Updates OWASP project related repositories."

    def add_arguments(self, parser) -> None:
        """Add command-line arguments to the parser.

        Args:
            parser (argparse.ArgumentParser): The argument parser instance.

        """
        parser.add_argument("--offset", default=0, required=False, type=int)

    def handle(self, *args, **options) -> None:
        """Handle the command execution.

        Args:
            *args: Variable length argument list.
            **options: Arbitrary keyword arguments containing command options.

        """
        active_projects = Project.active_projects.order_by("-created_at")
        active_projects_count = active_projects.count()
        gh = get_github_client()

        offset = options["offset"]
        projects = []
        for idx, project in enumerate(active_projects[offset:]):
            prefix = f"{idx + offset + 1} of {active_projects_count}"
            self.stdout.write(f"{prefix:<10} {project.owasp_url}\n")

            repository_urls = project.related_urls.copy()
            for repository_url in repository_urls:
                repository_path = get_repository_path(repository_url)
                if not repository_path:
                    logger.info("Couldn't get repository path for %s", repository_url)
                    continue

                try:
                    gh_repository = gh.get_repo(repository_path)
                except UnknownObjectException as e:
                    if e.data["status"] == "404" and "Not Found" in e.data["message"]:
                        project.invalid_urls = sorted(
                            {*(project.invalid_urls or []), repository_url}
                        )
                        project.related_urls.remove(repository_url)
                        project.save(update_fields=("invalid_urls", "related_urls"))
                    else:
                        logger.exception("Unexpected error fetching repository %s", repository_url)
                    continue

                project.invalid_urls = [
                    url for url in project.invalid_urls or [] if url != repository_url
                ]

                try:
                    organization = None
                    if gh_repository.organization is not None:
                        organization = Organization.update_data(
                            gh_repository.organization, save=False
                        )
                        if organization.pk is None and organization.login.lower() != OWASP_LOGIN:
                            # Projects also link to third-party tools. All public repositories of
                            # a related organization are imported, so an admin approves new ones.
                            organization.is_owasp_related_organization = False
                        organization.save()

                    _, repository = sync_repository(gh_repository, organization=organization)
                    project.repositories.add(repository)
                except Exception:
                    logger.exception("Error syncing repository %s", repository_url)
                    continue

            projects.append(project)

        # Bulk save data.
        Project.bulk_save(projects)
