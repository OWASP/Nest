import importlib
from types import SimpleNamespace
from unittest.mock import Mock, call

migration = importlib.import_module(
    "apps.github.migrations.0046_pullrequest_manually_related_issues"
)


class TestMigrateIssueRelationships:
    def test_classifies_keyword_and_manual_issues(self, mocker):
        repository = Mock(name="Repository")
        cross_repository = Mock(name="CrossRepository")

        pr = Mock(name="PullRequest")
        pr.body = "Closes #123 and fixes OWASP/other-repo#456"
        pr.repository = repository
        pr.related_issues.using.return_value.values_list.return_value = [10, 20, 30]

        pull_requests = mocker.Mock()
        pull_requests.using.return_value.select_related.return_value.iterator.return_value = [pr]

        repositories = mocker.Mock()
        repositories.using.return_value.filter.return_value.first.return_value = cross_repository

        first_issue_queryset = mocker.Mock()
        first_issue_queryset.values_list.return_value = [10]

        second_issue_queryset = mocker.Mock()
        second_issue_queryset.values_list.return_value = [20]

        issues = mocker.Mock()
        issues.using.return_value.filter.side_effect = [
            first_issue_queryset,
            second_issue_queryset,
        ]

        apps = mocker.Mock()
        apps.get_model.side_effect = [
            SimpleNamespace(objects=pull_requests),
            SimpleNamespace(objects=repositories),
            SimpleNamespace(objects=issues),
        ]

        schema_editor = SimpleNamespace(
            connection=SimpleNamespace(alias="default"),
        )

        migration.migrate_issue_relationships(apps, schema_editor)

        assert issues.using.return_value.filter.call_args_list == [
            call(
                repository=repository,
                number__in={123},
                id__in={10, 20, 30},
            ),
            call(
                repository=cross_repository,
                number__in={456},
                id__in={10, 20, 30},
            ),
        ]

        pr.closing_keyword_issues.set.assert_called_once_with({10, 20})
        pr.manually_related_issues.set.assert_called_once_with({10, 20, 30})

        pr.related_issues.set.assert_not_called()
        pr.related_issues.add.assert_not_called()
        pr.related_issues.remove.assert_not_called()

    def test_ignores_out_of_range_issue_numbers(self, mocker):
        repository = Mock(name="Repository")

        pr = Mock(name="PullRequest")
        pr.body = "Closes #9223372036854775808"
        pr.repository = repository
        pr.related_issues.using.return_value.values_list.return_value = [10]

        pull_requests = mocker.Mock()
        pull_requests.using.return_value.select_related.return_value.iterator.return_value = [pr]

        repositories = mocker.Mock()
        issues = mocker.Mock()

        apps = mocker.Mock()
        apps.get_model.side_effect = [
            SimpleNamespace(objects=pull_requests),
            SimpleNamespace(objects=repositories),
            SimpleNamespace(objects=issues),
        ]

        schema_editor = SimpleNamespace(
            connection=SimpleNamespace(alias="default"),
        )

        migration.migrate_issue_relationships(apps, schema_editor)

        issues.using.return_value.filter.assert_not_called()
        pr.closing_keyword_issues.set.assert_called_once_with(set())
        pr.manually_related_issues.set.assert_called_once_with({10})
