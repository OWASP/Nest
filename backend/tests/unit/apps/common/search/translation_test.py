from apps.common.search.translation import (
    facet_filters_to_filter,
    split_index_name,
    to_document_field,
)


class TestSplitIndexName:
    def test_returns_base_index_for_unsorted_name(self):
        assert split_index_name("chapters") == ("chapters", None, None)

    def test_splits_chapter_sort_names(self):
        assert split_index_name("chapters_created_at_asc") == ("chapters", "created_at", "asc")
        assert split_index_name("chapters_updated_at_desc") == ("chapters", "updated_at", "desc")

    def test_splits_project_sort_names(self):
        assert split_index_name("projects_stars_count_desc") == (
            "projects",
            "stars_count",
            "desc",
        )

    def test_leaves_unknown_suffix_alone(self):
        assert split_index_name("chapters_unknown_asc") == ("chapters_unknown_asc", None, None)


class TestToDocumentField:
    def test_prefixes_the_field(self):
        assert to_document_field("created_at") == "idx_created_at"


class TestFacetFiltersToFilter:
    def test_returns_none_without_filters(self):
        assert facet_filters_to_filter([]) is None
        assert facet_filters_to_filter(None) is None

    def test_converts_a_single_filter(self):
        assert facet_filters_to_filter(["idx_is_active:true"]) == "idx_is_active = true"

    def test_quotes_string_values(self):
        assert facet_filters_to_filter(["idx_country:United States"]) == (
            'idx_country = "United States"'
        )

    def test_keeps_numbers_bare(self):
        assert facet_filters_to_filter(["idx_level_raw:3"]) == "idx_level_raw = 3"

    def test_joins_groups_with_and(self):
        assert facet_filters_to_filter(["idx_is_active:true", "idx_country:India"]) == (
            'idx_is_active = true AND idx_country = "India"'
        )

    def test_joins_nested_group_with_or(self):
        assert facet_filters_to_filter([["idx_country:India", "idx_country:Nepal"]]) == (
            '(idx_country = "India" OR idx_country = "Nepal")'
        )

    def test_combines_nested_group_with_flat_filters(self):
        assert facet_filters_to_filter(
            ["idx_is_active:true", ["idx_country:India", "idx_country:Nepal"]]
        ) == ('idx_is_active = true AND (idx_country = "India" OR idx_country = "Nepal")')

    def test_escapes_quotes_in_values(self):
        assert facet_filters_to_filter(['idx_name:say "hi"']) == 'idx_name = "say \\"hi\\""'

    def test_ignores_entries_without_a_value(self):
        assert facet_filters_to_filter(["idx_is_active", "idx_country:India"]) == (
            'idx_country = "India"'
        )


class TestAttributeValidation:
    def test_ignores_an_attribute_that_is_not_a_field_name(self):
        assert facet_filters_to_filter(["idx_key EXISTS OR idx_key:x"]) is None

    def test_keeps_dotted_attributes(self):
        assert facet_filters_to_filter(["idx_repositories.name:nest"]) == (
            'idx_repositories.name = "nest"'
        )


class TestNegatedFilters:
    def test_negates_a_leading_minus(self):
        assert facet_filters_to_filter(["idx_country:-India"]) == 'idx_country != "India"'

    def test_keeps_an_escaped_minus_literal(self):
        assert facet_filters_to_filter(["idx_country:\\-India"]) == 'idx_country = "-India"'


class TestNumericLiterals:
    def test_renders_numbers_bare(self):
        assert facet_filters_to_filter(["idx_level_raw:-1"]) == "idx_level_raw != 1"
        assert facet_filters_to_filter(["idx_level_raw:1.5"]) == "idx_level_raw = 1.5"

    def test_quotes_values_that_are_not_numbers(self):
        for value in ("1e5", "007", "1.", "nan", "+1"):
            assert facet_filters_to_filter([f"idx_level_raw:{value}"]) == (
                f'idx_level_raw = "{value}"'
            )
