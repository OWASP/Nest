"""Strawberry Permission Classes for Project Health Metrics."""

from django.conf import settings
from strawberry.permission import BasePermission


class HasDashboardAccess(BasePermission):
    """Permission class to check if the user has dashboard access."""

    message = "You must have dashboard access to access this resource."

    def has_permission(self, source, info, **kwargs) -> bool:
        """Check if the user has dashboard access."""
        return (
            True
            # TODO(arkid15r): Remove the environment check when we have proper auth in place.
            if (
                settings.IS_E2E_ENVIRONMENT
                or settings.IS_FUZZ_ENVIRONMENT
                or settings.IS_STAGING_ENVIRONMENT
            )
            else (
                (user := info.context.request.user)
                and user.is_authenticated
                and user.github_user is not None
                and user.github_user.is_owasp_staff
            )
        )
