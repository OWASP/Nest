import time
from unittest.mock import MagicMock, Mock, patch

import pytest
from django.core.cache import cache, caches

from apps.common.search.backends.base import SearchBackendError
from apps.common.search.translation import SORT_ORDERS, SORTABLE_FIELDS
from apps.owasp.index import meilisearch as chapter_index


def build_backend(index_uid="test_chapters"):
    """Return a backend mock whose writes answer with a task."""
    backend = Mock()
    backend.index_uid.return_value = index_uid
    backend.update_settings.return_value = Mock(task_uid=1)
    backend.update_synonyms.return_value = Mock(task_uid=2)
    backend.get_document_keys.return_value = set()
    backend.add_documents.return_value = Mock(task_uid=3)
    backend.delete_documents.return_value = Mock(task_uid=4)
    return backend


def build_chapter(**kwargs):
    chapter = MagicMock()
    chapter.id = kwargs.get("id", 1)
    chapter.idx_geo_location = kwargs.get("idx_geo_location", (51.5074, -0.1278))
    chapter.is_indexable = kwargs.get("is_indexable", True)
    chapter.idx_key = kwargs.get("idx_key", "london")
    chapter.idx_name = kwargs.get("idx_name", "OWASP London")
    for field in chapter_index.ChapterIndex.fields:
        if not isinstance(getattr(chapter, field, None), str | int | list | bool | type(None)):
            setattr(chapter, field, "")
    return chapter


class TestBuildChapterDocument:
    def test_includes_every_index_field(self):
        document = chapter_index.build_chapter_document(build_chapter())

        for field in chapter_index.ChapterIndex.fields:
            assert field in document

    def test_carries_the_model_primary_key(self):
        document = chapter_index.build_chapter_document(build_chapter(id=7))

        assert document[chapter_index.PRIMARY_KEY] == "7"

    def test_adds_both_geo_shapes(self):
        document = chapter_index.build_chapter_document(build_chapter())

        assert document["_geoloc"] == {"lat": 51.5074, "lng": -0.1278}
        assert document["_geo"] == {"lat": 51.5074, "lng": -0.1278}

    def test_omits_geo_when_coordinates_are_missing(self):
        chapter = build_chapter(idx_geo_location=(None, None))

        document = chapter_index.build_chapter_document(chapter)

        assert "_geoloc" not in document
        assert "_geo" not in document


class TestGetChapterDocuments:
    def test_skips_chapters_without_coordinates(self):
        chapters = [
            build_chapter(idx_key="london"),
            build_chapter(idx_key="nowhere", idx_geo_location=(None, None), is_indexable=False),
        ]

        with patch.object(chapter_index.Chapter, "active_chapters") as mock_manager:
            mock_manager.select_related.return_value = chapters

            documents = chapter_index.get_chapter_documents()

        assert [document["idx_key"] for document in documents] == ["london"]


class TestGetSynonyms:
    def test_returns_empty_when_the_file_does_not_exist(self, tmp_path):
        with patch.object(chapter_index.settings, "BASE_DIR", tmp_path):
            assert chapter_index.get_synonyms("chapters") == {}

    def test_reads_the_shared_synonyms_format(self, tmp_path):
        synonyms_dir = tmp_path / "src" / "apps" / "owasp" / "index" / "synonyms"
        synonyms_dir.mkdir(parents=True)
        (synonyms_dir / "projects.txt").write_text(
            "# a comment line\n\nintegration standards, cre, opencre\nmern: express, react\n",
            encoding="utf-8",
        )

        with patch.object(chapter_index.settings, "BASE_DIR", tmp_path):
            synonyms = chapter_index.get_synonyms("projects")

        assert synonyms["cre"] == ["integration standards", "opencre"]
        assert synonyms["mern"] == ["express", "react"]
        assert "express" not in synonyms
        assert len(synonyms) == 4


class TestIndexChapters:
    def test_sends_settings_synonyms_and_documents(self):
        backend = build_backend()

        with (
            patch.object(
                chapter_index,
                "get_chapter_documents",
                return_value=[{chapter_index.PRIMARY_KEY: "1", "idx_key": "a"}],
            ),
            patch.object(chapter_index, "get_synonyms", return_value={}),
            patch.object(chapter_index, "_index_sorted_indexes"),
        ):
            count = chapter_index.index_chapters(backend=backend)

        assert count == 1
        assert backend.update_settings.call_args.args == (
            "test_chapters",
            chapter_index.CHAPTER_INDEX_SETTINGS,
        )
        assert backend.update_synonyms.call_args.args == ("test_chapters", {})
        assert backend.add_documents.call_args.args[0] == "test_chapters"
        assert backend.wait_for_task.call_count == 3

    def test_pushes_synonyms_when_the_index_has_them(self):
        backend = Mock()
        backend.index_uid.return_value = "test_chapters"
        backend.update_settings.return_value = Mock(task_uid=1)
        backend.update_synonyms.return_value = Mock(task_uid=2)
        backend.get_document_keys.return_value = set()
        backend.add_documents.return_value = Mock(task_uid=3)

        with (
            patch.object(chapter_index, "get_chapter_documents", return_value=[]),
            patch.object(chapter_index, "get_synonyms", return_value={"a": ["b"]}),
            patch.object(chapter_index, "_index_sorted_indexes"),
        ):
            chapter_index.index_chapters(backend=backend)

        assert backend.update_synonyms.call_args.args == ("test_chapters", {"a": ["b"]})

    def test_clears_synonyms_when_the_index_has_none(self):
        backend = Mock()
        backend.index_uid.return_value = "test_chapters"
        backend.update_settings.return_value = Mock(task_uid=1)
        backend.update_synonyms.return_value = Mock(task_uid=2)
        backend.get_document_keys.return_value = set()
        backend.add_documents.return_value = Mock(task_uid=3)

        with (
            patch.object(chapter_index, "get_chapter_documents", return_value=[]),
            patch.object(chapter_index, "get_synonyms", return_value={}),
            patch.object(chapter_index, "_index_sorted_indexes"),
        ):
            chapter_index.index_chapters(backend=backend)

        assert backend.update_synonyms.call_args.args == ("test_chapters", {})

    def test_deletes_the_documents_that_left_the_index(self):
        backend = build_backend()
        backend.get_document_keys.return_value = {"1", "2"}

        with (
            patch.object(
                chapter_index,
                "get_chapter_documents",
                return_value=[{chapter_index.PRIMARY_KEY: "1", "idx_key": "a"}],
            ),
            patch.object(chapter_index, "get_synonyms", return_value={}),
            patch.object(chapter_index, "_index_sorted_indexes"),
        ):
            chapter_index.index_chapters(backend=backend)

        assert backend.delete_documents.call_args.args == ("test_chapters", ["2"])

    def test_does_not_release_a_lock_another_run_took_over(self):
        backend = Mock()
        backend.index_uid.return_value = "test_chapters"
        backend.update_settings.return_value = Mock(task_uid=1)
        backend.update_synonyms.return_value = Mock(task_uid=2)
        backend.get_document_keys.return_value = set()
        backend.add_documents.return_value = Mock(task_uid=3)

        try:
            with (
                patch.object(chapter_index, "get_chapter_documents", return_value=[]),
                patch.object(chapter_index, "get_synonyms", return_value={}),
                patch.object(chapter_index, "_index_sorted_indexes"),
                patch.object(chapter_index.cache, "get", return_value="another-run"),
                patch.object(chapter_index.cache, "delete") as delete,
            ):
                chapter_index.index_chapters(backend=backend)

            delete.assert_not_called()
        finally:
            cache.delete("meilisearch-reindex-lock:chapters")

    def test_refuses_to_run_while_another_reindex_holds_the_lock(self):
        cache.add("meilisearch-reindex-lock:chapters", "1", 60)
        backend = Mock()

        try:
            with pytest.raises(SearchBackendError, match="already running"):
                chapter_index.index_chapters(backend=backend)
        finally:
            cache.delete("meilisearch-reindex-lock:chapters")

        backend.update_settings.assert_not_called()

    def test_renews_the_lock_while_the_reindex_runs(self, monkeypatch):
        monkeypatch.setattr(chapter_index, "REINDEX_LOCK_RENEW_IN_SECONDS", 0.01)

        # The cache proxy resolves per thread, so a patch on it is invisible to the
        # renewal thread. Patching the backend class covers every thread, and the test
        # fails the moment the renewal stops happening.
        with (
            patch.object(type(caches["default"]), "touch") as touch,
            chapter_index._reindex_lock("projects"),
        ):
            deadline = time.time() + 2
            while touch.call_count < 2 and time.time() < deadline:
                time.sleep(0.01)

        touch.assert_called_with(
            "meilisearch-reindex-lock:projects",
            chapter_index.REINDEX_LOCK_TIMEOUT_IN_SECONDS,
        )
        assert touch.call_count >= 2


def build_project(**kwargs):
    project = MagicMock()
    project.id = kwargs.get("id", 1)
    project.is_indexable = kwargs.get("is_indexable", True)
    project.idx_key = kwargs.get("idx_key", "www-project-example")
    for field in chapter_index.ProjectIndex.fields:
        if not isinstance(getattr(project, field, None), str | int | list | bool | type(None)):
            setattr(project, field, "")
    return project


class TestBuildProjectDocument:
    def test_includes_every_index_field(self):
        document = chapter_index.build_project_document(build_project())

        for field in chapter_index.ProjectIndex.fields:
            assert field in document

    def test_carries_the_model_primary_key(self):
        document = chapter_index.build_project_document(build_project(id=7))

        assert document[chapter_index.PRIMARY_KEY] == "7"

    def test_adds_no_geo_fields(self):
        document = chapter_index.build_project_document(build_project())

        assert "_geo" not in document
        assert "_geoloc" not in document

    def test_keeps_a_missing_ranking_field_null(self):
        project = build_project()
        project.idx_level_raw = None
        project.idx_health_score = None

        document = chapter_index.build_project_document(project)

        # Meilisearch puts a null last in both directions, the same as Algolia, so a
        # project without a level keeps sorting after every project that has one.
        assert document["idx_level_raw"] is None
        assert document["idx_health_score"] is None

    def test_keeps_a_present_ranking_field(self):
        project = build_project()
        project.idx_level_raw = 2.5
        project.idx_health_score = 81

        document = chapter_index.build_project_document(project)

        assert document["idx_level_raw"] == 2.5
        assert document["idx_health_score"] == 81


class TestGetProjectDocuments:
    def test_skips_projects_that_are_not_indexable(self):
        projects = [
            build_project(idx_key="indexable"),
            build_project(idx_key="inactive", is_indexable=False),
        ]

        with patch.object(chapter_index.Project, "objects") as mock_manager:
            queryset = mock_manager.prefetch_related.return_value
            queryset.filter.return_value.distinct.return_value = projects

            documents = chapter_index.get_project_documents()

        assert [document["idx_key"] for document in documents] == ["indexable"]


class TestIndexProjects:
    def test_sends_settings_synonyms_and_documents(self):
        backend = build_backend("test_projects")

        with (
            patch.object(
                chapter_index,
                "get_project_documents",
                return_value=[{chapter_index.PRIMARY_KEY: "1", "idx_key": "a"}],
            ),
            patch.object(chapter_index, "get_synonyms", return_value={}),
            patch.object(chapter_index, "_index_sorted_indexes"),
        ):
            count = chapter_index.index_projects(backend=backend)

        assert count == 1
        assert backend.update_settings.call_args.args == (
            "test_projects",
            chapter_index.PROJECT_INDEX_SETTINGS,
        )
        assert backend.update_synonyms.call_args.args == ("test_projects", {})
        assert backend.add_documents.call_args.args[0] == "test_projects"
        assert backend.wait_for_task.call_count == 3


class TestSortedIndexes:
    def test_chapters_have_one_sorted_index_per_sort_option(self):
        expected = {
            f"{field}_{order}"
            for field in SORTABLE_FIELDS["chapters"]
            for order in SORT_ORDERS
        }

        assert set(chapter_index.CHAPTER_SORT_REPLICAS) == expected

    def test_projects_have_one_sorted_index_per_sort_option(self):
        expected = {
            f"{field}_{order}"
            for field in SORTABLE_FIELDS["projects"]
            for order in SORT_ORDERS
        }

        assert set(chapter_index.PROJECT_SORT_REPLICAS) == expected

    def test_sorted_index_names_match_the_frontend(self):
        assert chapter_index.sorted_index_name("chapters", "created_at_desc") == (
            "chapters_created_at_desc"
        )

    def test_sorted_indexes_rank_on_the_sort_alone(self):
        settings = chapter_index.get_sorted_index_settings(chapter_index.CHAPTER_INDEX_SETTINGS)

        assert settings["rankingRules"] == ["sort"]
        assert settings["filterableAttributes"] == (
            chapter_index.CHAPTER_INDEX_SETTINGS["filterableAttributes"]
        )

    def test_index_chapters_writes_every_sorted_index(self):
        backend = Mock()
        backend.index_uid.side_effect = lambda name: f"test_{name}"
        backend.update_settings.return_value = Mock(task_uid=1)
        backend.update_synonyms.return_value = Mock(task_uid=2)
        backend.get_document_keys.return_value = set()
        backend.add_documents.return_value = Mock(task_uid=3)

        with (
            patch.object(
                chapter_index,
                "get_chapter_documents",
                return_value=[{chapter_index.PRIMARY_KEY: "1", "idx_key": "a"}],
            ),
            patch.object(chapter_index, "get_synonyms", return_value={}),
        ):
            chapter_index.index_chapters(backend=backend)

        written = {call.args[0] for call in backend.update_settings.call_args_list}
        for replica in chapter_index.CHAPTER_SORT_REPLICAS:
            assert f"test_chapters_{replica}" in written

    def test_sorted_indexes_take_the_base_synonyms(self):
        backend = Mock()
        backend.index_uid.side_effect = lambda name: f"test_{name}"
        backend.update_settings.return_value = Mock(task_uid=1)
        backend.update_synonyms.return_value = Mock(task_uid=2)
        backend.get_document_keys.return_value = set()
        backend.add_documents.return_value = Mock(task_uid=3)
        synonyms = {"js": ["javascript"]}
        base_put = f"test_{chapter_index.PROJECT_INDEX_NAME}"

        with (
            patch.object(chapter_index, "get_project_documents", return_value=[]),
            patch.object(chapter_index, "get_synonyms", return_value=synonyms) as mock_synonyms,
        ):
            chapter_index.index_projects(backend=backend)

        # A sorted index reads the synonyms of its base index, never its own name.
        assert {call.args[0] for call in mock_synonyms.call_args_list} == {
            chapter_index.PROJECT_INDEX_NAME
        }

        puts = {call.args[0]: call.args[1] for call in backend.update_synonyms.call_args_list}
        assert puts[base_put] == synonyms
        sorted_puts = {path: body for path, body in puts.items() if path != base_put}
        assert len(sorted_puts) == len(chapter_index.PROJECT_SORT_REPLICAS)
        for body in sorted_puts.values():
            assert body == synonyms


class TestSortableAttributes:
    def test_chapters_cover_every_frontend_sort_option(self):
        sortable = {
            field.removeprefix("idx_")
            for field in chapter_index.CHAPTER_INDEX_SETTINGS["sortableAttributes"]
        }

        assert set(SORTABLE_FIELDS["chapters"]) <= sortable
        assert "_geo" in chapter_index.CHAPTER_INDEX_SETTINGS["sortableAttributes"]

    def test_projects_cover_every_frontend_sort_option(self):
        sortable = {
            field.removeprefix("idx_")
            for field in chapter_index.PROJECT_INDEX_SETTINGS["sortableAttributes"]
        }

        assert set(SORTABLE_FIELDS["projects"]) <= sortable


class TestTypoTolerance:
    def test_thresholds_match_the_algolia_defaults(self):
        for settings in (
            chapter_index.CHAPTER_INDEX_SETTINGS,
            chapter_index.PROJECT_INDEX_SETTINGS,
        ):
            assert settings["typoTolerance"]["minWordSizeForTypos"] == {
                "oneTypo": 4,
                "twoTypos": 8,
            }


class TestRankingRules:
    def test_chapters_rank_distance_where_algolia_ranks_geolocation(self):
        assert chapter_index.CHAPTER_INDEX_SETTINGS["rankingRules"][:3] == [
            "typo",
            "sort",
            "words",
        ]

    def test_projects_still_sort_ahead_of_the_relevance_rules(self):
        assert chapter_index.PROJECT_INDEX_SETTINGS["rankingRules"][0] == "sort"

    def test_projects_keep_the_algolia_custom_ranking(self):
        assert chapter_index.PROJECT_INDEX_SETTINGS["rankingRules"][-6:] == [
            "idx_level_raw:desc",
            "idx_health_score:desc",
            "idx_stars_count:desc",
            "idx_contributors_count:desc",
            "idx_forks_count:desc",
            "idx_updated_at:desc",
        ]

    def test_chapter_searchable_attributes_match_the_source_index(self):
        assert "idx_summary" not in chapter_index.CHAPTER_INDEX_SETTINGS["searchableAttributes"]

    def test_merges_overlapping_synonym_groups(self, tmp_path):
        synonyms_dir = tmp_path / "src" / "apps" / "owasp" / "index" / "synonyms"
        synonyms_dir.mkdir(parents=True)
        (synonyms_dir / "projects.txt").write_text(
            "integration standards, cre\ncre, opencre\n",
            encoding="utf-8",
        )

        with patch.object(chapter_index.settings, "BASE_DIR", tmp_path):
            synonyms = chapter_index.get_synonyms("projects")

        assert synonyms["cre"] == ["integration standards", "opencre"]
        assert synonyms["opencre"] == ["cre"]
        assert synonyms["integration standards"] == ["cre"]


class TestReindexLockOwnership:
    def test_stops_uploading_when_the_lock_is_lost(self):
        backend = build_backend()
        lock = Mock()
        lock.ensure_owned.side_effect = SearchBackendError("lost its lock")

        with pytest.raises(SearchBackendError, match="lost its lock"):
            chapter_index._send_documents(backend, "chapters", [{"id": "1"}], lock)

        backend.add_documents.assert_not_called()

    def test_stops_before_deleting_when_the_lock_is_lost(self):
        backend = build_backend()
        backend.get_document_keys.return_value = {"1", "2"}
        lock = Mock()
        lock.ensure_owned.side_effect = [None, SearchBackendError("lost its lock")]

        with pytest.raises(SearchBackendError, match="lost its lock"):
            chapter_index._send_documents(backend, "chapters", [{"id": "1"}], lock)

        backend.delete_documents.assert_not_called()

    def test_marks_the_lock_lost_when_ownership_cannot_be_proven(self, monkeypatch):
        monkeypatch.setattr(chapter_index, "REINDEX_LOCK_RENEW_IN_SECONDS", 0.01)

        try:
            with (
                patch.object(type(caches["default"]), "get", return_value="another-run"),
                chapter_index._reindex_lock("projects") as lock,
            ):
                deadline = time.time() + 2
                while not lock.lost.is_set() and time.time() < deadline:
                    time.sleep(0.01)
        finally:
            cache.delete("meilisearch-reindex-lock:projects")

        assert lock.lost.is_set()

    def test_marks_the_lock_lost_when_the_cache_fails(self, monkeypatch):
        monkeypatch.setattr(chapter_index, "REINDEX_LOCK_RENEW_IN_SECONDS", 0.01)

        try:
            with (
                patch.object(
                    type(caches["default"]),
                    "touch",
                    side_effect=RuntimeError("cache down"),
                ),
                chapter_index._reindex_lock("projects") as lock,
            ):
                deadline = time.time() + 2
                while not lock.lost.is_set() and time.time() < deadline:
                    time.sleep(0.01)
        finally:
            cache.delete("meilisearch-reindex-lock:projects")

        assert lock.lost.is_set()

    def test_keeps_the_reindex_error_when_the_lock_cannot_be_released(self):
        message = "the indexer failed"
        try:
            with (
                patch.object(
                    type(caches["default"]),
                    "get",
                    side_effect=RuntimeError(message),
                ),
                pytest.raises(SearchBackendError, match=message),
                chapter_index._reindex_lock("chapters"),
            ):
                raise SearchBackendError(message)
        finally:
            cache.delete("meilisearch-reindex-lock:chapters")

    def test_a_failed_release_does_not_fail_the_run(self):
        message = "cache down"
        try:
            with (
                patch.object(
                    type(caches["default"]),
                    "get",
                    side_effect=RuntimeError(message),
                ),
                chapter_index._reindex_lock("chapters"),
            ):
                pass
        finally:
            cache.delete("meilisearch-reindex-lock:chapters")
