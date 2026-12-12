from unittest.mock import MagicMock, Mock, patch

from apps.common.search.translation import SORTABLE_FIELDS
from apps.owasp.index import meilisearch as chapter_index


def build_chapter(**kwargs):
    chapter = MagicMock()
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
            build_chapter(idx_key="nowhere", is_indexable=False),
        ]

        with patch.object(chapter_index.Chapter, "active_chapters") as mock_manager:
            mock_manager.select_related.return_value = chapters

            documents = chapter_index.get_chapter_documents()

        assert [document["idx_key"] for document in documents] == ["london"]


class TestGetSynonyms:
    def test_returns_empty_when_the_file_does_not_exist(self):
        assert chapter_index.get_synonyms("chapters") == {}

    def test_reads_the_shared_synonyms_format(self, tmp_path):
        synonyms_dir = tmp_path / "src" / "apps" / "owasp" / "index" / "synonyms"
        synonyms_dir.mkdir(parents=True)
        (synonyms_dir / "projects.txt").write_text(
            "integration standards, cre, opencre\nmern: express, react\n",
            encoding="utf-8",
        )

        with patch.object(chapter_index.settings, "BASE_DIR", tmp_path):
            synonyms = chapter_index.get_synonyms("projects")

        assert synonyms["cre"] == ["integration standards", "opencre"]
        assert synonyms["mern"] == ["express", "react"]


class TestIndexChapters:
    def test_sends_settings_and_documents(self):
        backend = Mock()
        backend.index_uid.return_value = "test_chapters"
        backend.request.return_value = {"taskUid": 1}

        with (
            patch.object(chapter_index, "get_chapter_documents", return_value=[{"idx_key": "a"}]),
            patch.object(chapter_index, "get_synonyms", return_value={}),
        ):
            count = chapter_index.index_chapters(backend=backend)

        assert count == 1
        assert backend.request.call_args_list[0].args == (
            "PATCH",
            "/indexes/test_chapters/settings",
            chapter_index.CHAPTER_INDEX_SETTINGS,
        )
        assert backend.request.call_args_list[1].args[0] == "POST"
        assert backend.wait_for_task.call_count == 2
        assert (
            backend.request.call_args_list[1]
            .args[1]
            .startswith("/indexes/test_chapters/documents?primaryKey=idx_key")
        )

    def test_pushes_synonyms_when_the_index_has_them(self):
        backend = Mock()
        backend.index_uid.return_value = "test_chapters"
        backend.request.return_value = {"taskUid": 1}

        with (
            patch.object(chapter_index, "get_chapter_documents", return_value=[]),
            patch.object(chapter_index, "get_synonyms", return_value={"a": ["b"]}),
        ):
            chapter_index.index_chapters(backend=backend)

        assert backend.request.call_args_list[1].args == (
            "PUT",
            "/indexes/test_chapters/settings/synonyms",
            {"a": ["b"]},
        )


def build_project(**kwargs):
    project = MagicMock()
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

    def test_adds_no_geo_fields(self):
        document = chapter_index.build_project_document(build_project())

        assert "_geo" not in document
        assert "_geoloc" not in document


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
    def test_sends_settings_and_documents(self):
        backend = Mock()
        backend.index_uid.return_value = "test_projects"
        backend.request.return_value = {"taskUid": 1}

        with (
            patch.object(chapter_index, "get_project_documents", return_value=[{"idx_key": "a"}]),
            patch.object(chapter_index, "get_synonyms", return_value={}),
        ):
            count = chapter_index.index_projects(backend=backend)

        assert count == 1
        assert backend.request.call_args_list[0].args == (
            "PATCH",
            "/indexes/test_projects/settings",
            chapter_index.PROJECT_INDEX_SETTINGS,
        )
        assert backend.request.call_args_list[1].args[0] == "POST"
        assert (
            backend.request.call_args_list[1]
            .args[1]
            .startswith("/indexes/test_projects/documents?primaryKey=idx_key")
        )

    def test_pushes_synonyms_when_the_index_has_them(self):
        backend = Mock()
        backend.index_uid.return_value = "test_projects"
        backend.request.return_value = {"taskUid": 1}

        with (
            patch.object(chapter_index, "get_project_documents", return_value=[]),
            patch.object(chapter_index, "get_synonyms", return_value={"a": ["b"]}),
        ):
            chapter_index.index_projects(backend=backend)

        assert backend.request.call_args_list[1].args == (
            "PUT",
            "/indexes/test_projects/settings/synonyms",
            {"a": ["b"]},
        )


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
