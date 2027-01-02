"""Link pull requests to issues via closing keywords in PR body."""

import logging
import re

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.github.models.issue import Issue
from apps.github.models.pull_request import PullRequest
from apps.github.models.repository import Repository

logger: logging.Logger = logging.getLogger(__name__)

MAX_ISSUE_NUMBER = 2**63 - 1
MAX_ISSUE_NUMBER_DIGITS = 19


class Command(BaseCommand):
    """Link pull requests to issues via closing keywords."""

    help = "Link pull requests to issues via closing keywords."

    pattern = re.compile(
        r"\b(?:close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved)\b:?\s+"
        r"(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+))?#(?P<number>\d+)\b",
        re.IGNORECASE,
    )

    def handle(self, *args, **options):
        """Find and link issues referenced in pull request descriptions."""
        logger.info("Linking PRs to issues using closing keywords")

        linked_issues_count = 0
        repository_cache = {}

        pull_request_ids = PullRequest.objects.values_list("pk", flat=True)

        for pull_request_id in pull_request_ids:
            with transaction.atomic():
                try:
                    pr = (
                        PullRequest.objects.select_related("repository")
                        .select_for_update(of=("self",))
                        .get(pk=pull_request_id)
                    )
                except PullRequest.DoesNotExist:
                    logger.info("Skipping deleted PR with ID %s", pull_request_id)
                    continue

                if not pr.repository:
                    logger.info("Skipping PR #%s: no repository", pr.number)
                    continue

                issues_by_repository = {}
                has_unresolved_references = False

                for match in self.pattern.finditer(pr.body or ""):
                    number_text = match.group("number")

                    if len(number_text) > MAX_ISSUE_NUMBER_DIGITS:
                        logger.warning(
                            "Skipping oversized issue number in PR #%s",
                            pr.number,
                        )
                        has_unresolved_references = True
                        continue

                    issue_number = int(number_text)

                    if issue_number > MAX_ISSUE_NUMBER:
                        logger.warning(
                            "Skipping out-of-range issue number in PR #%s",
                            pr.number,
                        )
                        has_unresolved_references = True
                        continue

                    owner = match.group("owner")
                    repo_name = match.group("repo")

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
                        issues_by_repository.setdefault(repository, set()).add(
                            issue_number
                        )
                    else:
                        has_unresolved_references = True

                desired_issue_ids = set()
                issue_numbers_by_id = {}

                for repository, issue_numbers in issues_by_repository.items():
                    issues = Issue.objects.filter(
                        repository=repository,
                        number__in=issue_numbers,
                    )

                    resolved_issue_numbers = set()
                    for issue in issues:
                        resolved_issue_numbers.add(issue.number)
                        issue_numbers_by_id[issue.id] = issue.number
                        desired_issue_ids.add(issue.id)

                    if issue_numbers - resolved_issue_numbers:
                        has_unresolved_references = True

                existing_ids = set(
                    pr.related_issues.values_list("id", flat=True)
                )
                previously_linked_ids = set(
                    pr.closing_keyword_issues.values_list("id", flat=True)
                )
                manual_issue_ids = set(
                    pr.manually_related_issues.values_list("id", flat=True)
                )

                new_ids = desired_issue_ids - existing_ids

                tracked_issue_ids = (
                    previously_linked_ids | new_ids
                    if has_unresolved_references
                    else (previously_linked_ids & desired_issue_ids) | new_ids
                )

                obsolete_ids = (
                    previously_linked_ids - tracked_issue_ids - manual_issue_ids
                )

                if previously_linked_ids != tracked_issue_ids:
                    pr.closing_keyword_issues.set(tracked_issue_ids)

                if new_ids:
                    pr.related_issues.add(*new_ids)

                if obsolete_ids:
                    pr.related_issues.remove(*obsolete_ids)

                linked_issues_count += len(new_ids)

                if new_ids:
                    self.stdout.write(
                        f"Linked PR #{pr.number} ({pr.repository.name}) -> Issues "
                        + ", ".join(
                            str(issue_numbers_by_id[issue_id])
                            for issue_id in sorted(new_ids)
                        )
                    )

        self.stdout.write(f"Linked: {linked_issues_count}")
