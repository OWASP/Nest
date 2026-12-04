from unittest.mock import MagicMock, patch

import pytest
from django.db.models import Q

from apps.owasp.index.search import chapter_db
from apps.owasp.index.search.chapter_db import (
    apply_facet_filters,
    build_hit,
    facet_filter_to_q,
    get_top_contributors_by_repository,
    parse_index_name,
    search_chapters,
)


class TestParseIndexName:
    @pytest.mark.parametrize(
        ("index_name", "expected"),
        [
            ("chapters", ("chapters", None)),
            ("chapters_created_at_asc", ("chapters", "created_at")),
            ("chapters_created_at_desc", ("chapters", "-created_at")),
            ("chapters_updated_at_desc", ("chapters", "-updated_at")),
            ("chapters_unknown_desc", ("chapters_unknown_desc", None)),
        ],
    )
    def test_parse_index_name(self, index_name, expected):
        assert parse_index_name(index_name) == expected


class TestApplyFacetFilters:
    def test_supported_filters(self):
        queryset = MagicMock()
        queryset.filter.return_value = queryset
        apply_facet_filters(queryset, ["idx_is_active:true", "idx_country:India"])
        assert [c.args[0] for c in queryset.filter.call_args_list] == [
            Q(is_active=True),
            Q(country="India"),
        ]

    def test_inactive_filter(self):
        assert facet_filter_to_q("idx_is_active:false") == Q(is_active=False)

    def test_nested_group_is_or(self):
        queryset = MagicMock()
        queryset.filter.return_value = queryset
        apply_facet_filters(queryset, [["idx_country:India", "idx_country:Germany", "x:y"]])
        queryset.filter.assert_called_once_with(Q(country="India") | Q(country="Germany"))

    def test_ignores_unknown_and_malformed_filters(self):
        queryset = MagicMock()
        assert apply_facet_filters(queryset, ["idx_other:x", "nocolon", 5, [5]]) is queryset
        queryset.filter.assert_not_called()

    def test_none(self):
        queryset = MagicMock()
        assert apply_facet_filters(queryset, None) is queryset


class TestBuildHit:
    def test_build_hit(self):
        chapter = MagicMock(
            latitude=1.5,
            longitude=2.5,
            idx_country="UK",
            idx_created_at="2020-01-01",
            idx_is_active=True,
            idx_key="london",
            idx_leaders=["Alice"],
            idx_name="OWASP London",
            idx_region="England",
            idx_related_urls=["https://example.com"],
            idx_suggested_location="London, UK",
            idx_summary="summary",
            idx_tags=["web"],
            idx_updated_at="2021-01-01",
            idx_url="https://owasp.org/www-chapter-london",
        )
        contributors = [{"login": "alice"}]

        assert build_hit(chapter, top_contributors=contributors) == {
            "_geoloc": {"lat": 1.5, "lng": 2.5},
            "idx_country": "UK",
            "idx_created_at": "2020-01-01",
            "idx_is_active": True,
            "idx_key": "london",
            "idx_leaders": ["Alice"],
            "idx_name": "OWASP London",
            "idx_region": "England",
            "idx_related_urls": ["https://example.com"],
            "idx_suggested_location": "London, UK",
            "idx_summary": "summary",
            "idx_tags": ["web"],
            "idx_top_contributors": contributors,
            "idx_updated_at": "2021-01-01",
            "idx_url": "https://owasp.org/www-chapter-london",
        }


class TestTopContributorsByRepository:
    def test_empty(self):
        assert get_top_contributors_by_repository([]) == {}

    @patch.object(chapter_db, "RepositoryContributor")
    def test_groups_by_repository(self, mock_model):
        rows = [
            {
                "repository_id": repository_id,
                "user__avatar_url": f"a{login}",
                "user__login": login,
                "user__name": f"n{login}",
                "total_contributions": count,
            }
            for repository_id, login, count in ((1, "u0", 100), (1, "u1", 90), (2, "v", 5))
        ]
        chain = mock_model.objects.by_humans.return_value.to_community_repositories.return_value
        query = chain.filter.return_value.values.return_value.annotate.return_value
        ranked = query.annotate.return_value
        ranked.filter.return_value.order_by.return_value = rows

        result = get_top_contributors_by_repository([1, 2])

        # The cap is applied in the query, not after fetching the rows.
        ranked.filter.assert_called_once_with(rank__lte=chapter_db.TOP_CONTRIBUTORS_LIMIT)
        ranked.filter.return_value.order_by.assert_called_once_with("repository_id", "rank")

        assert result[1][0] == {
            "avatar_url": "au0",
            "contributions_count": 100,
            "id": "u0",
            "login": "u0",
            "name": "nu0",
        }
        assert [c["login"] for c in result[1]] == ["u0", "u1"]
        assert [c["login"] for c in result[2]] == ["v"]


class TestSearchChapters:
    def _queryset(self, chapters, total):
        queryset = MagicMock()
        for method in ("filter", "annotate", "order_by"):
            getattr(queryset, method).return_value = queryset
        queryset.count.return_value = total
        queryset.__getitem__.return_value = chapters
        return queryset

    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={7: [{"x": 1}]})
    @patch.object(chapter_db, "annotate_relevance", side_effect=lambda qs, _: qs)
    @patch.object(chapter_db, "Chapter")
    def test_query_orders_by_relevance_and_slices_page(
        self, mock_chapter, mock_relevance, mock_contributors
    ):
        chapter = MagicMock(owasp_repository_id=7, latitude=1, longitude=2)
        queryset = self._queryset([chapter], 25)
        mock_chapter.objects.select_related.return_value = queryset

        result = search_chapters("london", hits_per_page=10, page=3)

        mock_relevance.assert_called_once()
        queryset.order_by.assert_called_with(
            "-relevance", "effective_created_at", "-effective_updated_at", "key"
        )
        queryset.__getitem__.assert_called_once_with(slice(20, 30))
        mock_contributors.assert_called_once_with([7])
        assert result["nbPages"] == 3
        assert result["hits"][0]["idx_top_contributors"] == [{"x": 1}]

    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={})
    @patch.object(chapter_db, "annotate_relevance", side_effect=lambda qs, _: qs)
    @patch.object(chapter_db, "Chapter")
    def test_sorted_replica_ranks_by_date_first(self, mock_chapter, mock_relevance, mock_contrib):
        queryset = self._queryset([], 0)
        mock_chapter.objects.select_related.return_value = queryset

        search_chapters("london", order_by="-created_at")
        mock_relevance.assert_called_once()

        queryset.order_by.assert_called_with("-effective_created_at", "key")

    @patch.object(chapter_db, "annotate_distance", side_effect=lambda qs, *_: qs)
    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={})
    @patch.object(chapter_db, "Chapter")
    def test_around_orders_by_distance(self, mock_chapter, mock_contrib, mock_distance):
        queryset = self._queryset([], 0)
        mock_chapter.objects.select_related.return_value = queryset

        search_chapters("", around=(1.0, 2.0))

        mock_distance.assert_called_once()
        mock_contrib.assert_called_once_with([])
        queryset.order_by.assert_called_with(
            "distance_km", "effective_created_at", "-effective_updated_at", "key"
        )
