import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.admin.utils import get_fields_from_path

from apps.mentorship.admin.task import TaskAdmin
from apps.mentorship.models.task import Task


@pytest.fixture
def task_admin_instance():
    return TaskAdmin(model=Task, admin_site=AdminSite())


class TestTaskAdmin:
    def test_search_fields_resolve_to_model_fields(self, task_admin_instance):
        for search_field in task_admin_instance.search_fields:
            get_fields_from_path(Task, search_field.lstrip("^=@"))

    def test_search_by_assignee_login(self, task_admin_instance):
        assert "assignee__login" in task_admin_instance.search_fields
