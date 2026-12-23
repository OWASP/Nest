"""Verify visibility for stored GitHub repositories before publishing activity."""

from itertools import batched

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.github.auth import get_github_client
from apps.github.models.repository import Repository

BATCH_SIZE = 50


class Command(BaseCommand):
    """Refresh visibility without importing contributions or changing repository links."""

    help = "Confirm the visibility of stored GitHub repositories"

    def add_arguments(self, parser):
        """Allow backend startup to initialize only repositories without an observation."""
        parser.add_argument("--unverified-only", action="store_true")

    def handle(self, *args, **options):
        """Read visibility by stable GitHub ID, including repositories without project links."""
        repositories = Repository.objects.exclude(node_id="").order_by("pk")
        if options["unverified_only"]:
            repositories = repositories.filter(visibility_checked_at__isnull=True)
        if not repositories.exists():
            return

        client = get_github_client()
        try:
            for repositories_batch in batched(
                repositories.iterator(chunk_size=BATCH_SIZE), BATCH_SIZE, strict=False
            ):
                self._sync_batch(client.requester, repositories_batch)
        finally:
            client.close()

    def _sync_batch(self, requester, repositories):
        """Match GraphQL results by request alias, including missing repositories."""
        variables = {f"repo{index}": repo.node_id for index, repo in enumerate(repositories)}
        arguments = ", ".join(f"${alias}: ID!" for alias in variables)
        fields = "\n".join(
            f"{alias}: node(id: ${alias}) {{ ... on Repository {{ visibility }} }}"
            for alias in variables
        )
        query = f"query RepositoryVisibility({arguments}) {{ {fields} }}"
        checked_at = timezone.now()
        _, response = requester.requestJsonAndCheck(
            "POST", requester.graphql_url, input={"query": query, "variables": variables}
        )
        nodes = response.get("data")
        if (
            not isinstance(nodes, dict)
            or nodes.keys() != variables.keys()
            or any(error.get("type") != "NOT_FOUND" for error in response.get("errors", ()))
        ):
            message = "GitHub returned incomplete repository visibility results"
            raise CommandError(message)

        for alias, repository in zip(variables, repositories, strict=True):
            visibility = (nodes[alias] or {}).get("visibility")
            repository.record_visibility(is_public=visibility == "PUBLIC", checked_at=checked_at)
