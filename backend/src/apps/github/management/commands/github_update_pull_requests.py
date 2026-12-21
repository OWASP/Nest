"""Link pull requests to issues via closing keywords in PR body."""

import logging
import re

from django.core.management.base import BaseCommand

from apps.github.models.issue import Issue
from apps.github.models.pull_request import PullRequest
from apps.github.models.repository import Repository

logger: logging.Logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Link pull requests to their referenced issues."""

    help = "Link pull requests to issues via closing keywords."

    pattern = re.compile(
        r"\b(?:close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved)\b:?\s+"
        r"(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+))?#(?P<number>\d+)\b",
        re.IGNORECASE,
    )

    def handle(self, *args, **options):
        """Find and link issues referenced in pull request descriptions."""
        logger.info("Linking PRs to issues using closing keywords")

        linked_prs_count = 0
        updated_prs = []
        repository_cache = {}

        for pr in PullRequest.objects.select_related("repository").all():
            if not pr.repository:
                logger.info("Skipping PR #%s: no repository", pr.number)
                continue

            body = pr.body or ""
            matches = list(self.pattern.finditer(body))

            if not matches:
                logger.info("No closing keyword pattern found for PR #%s", pr.number)
                continue

            issues_by_repository = {}

            for match in matches:
                owner = match.group("owner")
                repo_name = match.group("repo")
                issue_number = int(match.group("number"))

                if owner and repo_name:
                    cache_key = (owner.lower(), repo_name.lower())

                    if cache_key not in repository_cache:
                        repository_cache[cache_key] = Repository.objects.filter(
                            owner__login__iexact=owner,
                            name__iexact=repo_name,
                        ).first()

                    repository = repository_cache[cache_key]
                else:
                    repository = pr.repository

                if repository:
                    issues_by_repository.setdefault(repository, set()).add(issue_number)

            existing_ids = set(pr.related_issues.values_list("id", flat=True))
            new_issues = []

            for repository, issue_numbers in issues_by_repository.items():
                issues = Issue.objects.select_related("repository__owner").filter(
                    repository=repository,
                    number__in=issue_numbers,
                )

                new_issues.extend(issue for issue in issues if issue.id not in existing_ids)

            if new_issues:
                new_ids = {issue.id for issue in new_issues}
                pr.related_issues.add(*new_ids)

                linked_prs_count += len(new_ids)
                updated_prs.append(pr)

                self.stdout.write(
                    f"Linked PR #{pr.number} ({pr.repository.name}) -> Issues "
                    + ", ".join(
                        (f"{issue.repository.owner.login}/" if issue.repository.owner else "")
                        + f"{issue.repository.name}#{issue.number}"
                        for issue in new_issues
                    )
                )

        if updated_prs:
            PullRequest.bulk_save(updated_prs)

        self.stdout.write(f"Linked: {linked_prs_count}")
