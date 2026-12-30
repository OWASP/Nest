"""Tests for board_activity.sync."""

from unittest.mock import Mock

import pytest
from requests.exceptions import RequestException

from apps.owasp.parsers.board_activity import sync


class TestFetchTree:
    """Tests for fetch_tree."""

    def test_returns_blob_paths_only(self, mocker):
        """Only tree entries of type=blob are returned in the path->sha map."""
        response = Mock()
        response.json.return_value = {
            "tree": [
                {"path": "a.md", "sha": "sha_a", "type": "blob"},
                {"path": "some/dir", "sha": "sha_dir", "type": "tree"},
                {"path": "b.md", "sha": "sha_b", "type": "blob"},
            ]
        }
        response.raise_for_status = Mock()
        mock_get = mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        result = sync.fetch_tree()

        assert result == {"a.md": "sha_a", "b.md": "sha_b"}
        mock_get.assert_called_once()

    def test_adds_authorization_when_token_set(self, mocker):
        """GITHUB_TOKEN env var is threaded through as a Bearer header."""
        response = Mock()
        response.json.return_value = {"tree": []}
        response.raise_for_status = Mock()
        mocker.patch.dict("os.environ", {"GITHUB_TOKEN": "secret123"})
        mock_get = mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        sync.fetch_tree()

        assert mock_get.call_args.kwargs["headers"]["Authorization"] == "Bearer secret123"

    def test_omits_authorization_when_token_absent(self, mocker):
        """No GITHUB_TOKEN means no Authorization header."""
        response = Mock()
        response.json.return_value = {"tree": []}
        response.raise_for_status = Mock()
        mocker.patch.dict("os.environ", {}, clear=True)
        mock_get = mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        sync.fetch_tree()

        assert "Authorization" not in mock_get.call_args.kwargs["headers"]


class TestTargetPaths:
    """Tests for target_paths filtering logic."""

    @pytest.fixture
    def tree(self):
        return {
            "meetings/202601.md": "s1",
            "meetings/_template.meeting.md": "s2",
            "meetings-historical/2025/202508.md": "s3",
            "meetings-historical/2025/202503-18.md": "s4",
            "meetings-historical/2025/README.md": "s5",
            "meetings-historical/2024/202412.md": "s6",
            "minutes-deprecated/2020/202003.md": "s7",
            "_data/votes.yml": "s8",
            "elections/2025_elections.md": "s9",
            "attachments/foo.pdf": "s10",
        }

    def test_yields_only_meeting_markdown_files(self, tree):
        """Upcoming meetings/, non-meeting files, non-.md, non-YYYYMM names are filtered out."""
        result = set(sync.target_paths(tree))

        assert result == {
            "meetings-historical/2025/202508.md",
            "meetings-historical/2025/202503-18.md",
            "meetings-historical/2024/202412.md",
            "minutes-deprecated/2020/202003.md",
        }

    def test_filters_by_year(self, tree):
        """--year restricts to files with matching 4-digit prefix."""
        result = set(sync.target_paths(tree, year=2025))

        assert result == {
            "meetings-historical/2025/202508.md",
            "meetings-historical/2025/202503-18.md",
        }

    def test_filters_by_year_and_month(self, tree):
        """--year + --month restricts to YYYYMM prefix."""
        result = set(sync.target_paths(tree, year=2025, month=8))

        assert result == {"meetings-historical/2025/202508.md"}

    def test_single_path_short_circuits(self, tree):
        """Passing --path returns that path only when present and eligible."""
        result = list(sync.target_paths(tree, path="meetings-historical/2025/202508.md"))

        assert result == ["meetings-historical/2025/202508.md"]

    def test_single_path_absent_yields_nothing(self, tree):
        """Missing --path yields no results."""
        result = list(sync.target_paths(tree, path="nonexistent.md"))

        assert result == []

    def test_single_path_rejects_ineligible_blob(self, tree):
        """--path still applies meeting-file eligibility checks."""
        result = list(sync.target_paths(tree, path="meetings-historical/2025/README.md"))

        assert result == []

    def test_month_without_year_raises(self, tree):
        """Month without year is rejected at the sync API boundary."""
        with pytest.raises(ValueError, match="month requires year"):
            list(sync.target_paths(tree, month=8))

    @pytest.mark.parametrize("month", [0, -1, 13, 100])
    def test_rejects_month_out_of_range(self, tree, month):
        """Month outside 1-12 is rejected instead of silently matching nothing."""
        with pytest.raises(ValueError, match="month must be between"):
            list(sync.target_paths(tree, year=2025, month=month))

    @pytest.mark.parametrize("year", [1, 202, 10000])
    def test_rejects_non_four_digit_year(self, tree, year):
        """Year outside 1000-9999 is rejected so short prefixes don't match multiple years."""
        with pytest.raises(ValueError, match="4-digit"):
            list(sync.target_paths(tree, year=year))


class TestFetchFileContent:
    """Tests for fetch_file_content status handling."""

    def test_returns_text_on_2xx(self, mocker):
        """A 200 response returns the body text."""
        response = Mock(ok=True, status_code=200, text="hello")
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md") == "hello"

    def test_returns_text_when_expected_sha_matches(self, mocker):
        """A 200 response returns decoded text when raw bytes match expected_sha."""
        raw = b"meeting A\n"
        sha = sync.compute_git_blob_sha(raw)
        response = Mock(ok=True, status_code=200, content=raw, text=raw.decode("utf-8"))
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md", expected_sha=sha) == "meeting A\n"

    def test_returns_none_when_expected_sha_mismatches(self, mocker):
        """A 200 response returns None when raw bytes do not match expected_sha."""
        raw_a = b"meeting A\n"
        sha_b = sync.compute_git_blob_sha(b"meeting B\n")
        response = Mock(ok=True, status_code=200, content=raw_a, text=raw_a.decode("utf-8"))
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md", expected_sha=sha_b) is None

    def test_returns_none_when_empty_body_mismatches_expected_sha(self, mocker):
        """An empty 200 body returns None when expected_sha is for non-empty content."""
        sha_b = sync.compute_git_blob_sha(b"meeting B\n")
        response = Mock(ok=True, status_code=200, content=b"", text="")
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md", expected_sha=sha_b) is None

    def test_returns_empty_string_when_empty_body_matches_empty_blob_sha(self, mocker):
        """An empty 200 body returns empty string when expected_sha is the empty blob SHA."""
        empty_sha = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
        assert sync.compute_git_blob_sha(b"") == empty_sha
        response = Mock(ok=True, status_code=200, content=b"", text="")
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md", expected_sha=empty_sha) == ""

    def test_returns_none_on_non_ok(self, mocker):
        """A non-ok response returns None so sync_file can treat it as ERRORED."""
        response = Mock(ok=False, status_code=404, text="error body")
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=response,
        )

        assert sync.fetch_file_content("p.md") is None

    def test_returns_none_on_request_exception(self, mocker):
        """A connection error returns None rather than propagating."""
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            side_effect=RequestException("boom"),
        )

        assert sync.fetch_file_content("p.md") is None


class TestSyncFile:
    """Tests for sync_file per-file behavior."""

    def test_unchanged_when_checksum_matches(self, mocker):
        """Existing meeting with matching blob SHA is skipped."""
        existing = Mock(source_checksum="abc")
        mock_qs = Mock()
        mock_qs.first.return_value = existing
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mock_fetch = mocker.patch("apps.owasp.parsers.board_activity.sync.fetch_file_content")

        result = sync.sync_file("meetings/202601.md", "abc")

        assert result == sync.SyncStatus.UNCHANGED
        mock_fetch.assert_not_called()

    def test_force_reparses_even_when_checksum_matches(self, mocker):
        """--force triggers a re-parse regardless of checksum."""
        existing = Mock(source_checksum="abc")
        mock_qs = Mock()
        mock_qs.first.return_value = existing
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_file_content",
            return_value="markdown content",
        )
        client = Mock()
        client.set_prompt.return_value = client
        client.set_input.return_value = client
        client.parse.return_value = Mock()
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.OpenAi",
            return_value=client,
        )
        mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        result = sync.sync_file("p.md", "abc", force=True)

        assert result == sync.SyncStatus.UPDATED

    def test_empty_content_skips(self, mocker):
        """Empty fetch response yields SKIPPED without an LLM call."""
        mock_qs = Mock()
        mock_qs.first.return_value = None
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch("apps.owasp.parsers.board_activity.sync.fetch_file_content", return_value="")
        mock_openai = mocker.patch("apps.owasp.parsers.board_activity.sync.OpenAi")

        result = sync.sync_file("p.md", "sha")

        assert result == sync.SyncStatus.SKIPPED
        mock_openai.assert_not_called()

    def test_fetch_failure_yields_errored(self, mocker):
        """A failed fetch (None) yields ERRORED rather than SKIPPED."""
        mock_qs = Mock()
        mock_qs.first.return_value = None
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_file_content", return_value=None
        )
        mock_openai = mocker.patch("apps.owasp.parsers.board_activity.sync.OpenAi")

        result = sync.sync_file("p.md", "sha")

        assert result == sync.SyncStatus.ERRORED
        mock_openai.assert_not_called()

    def test_llm_failure_yields_errored(self, mocker):
        """LLM returning None yields ERRORED and skips DB writes."""
        mock_qs = Mock()
        mock_qs.first.return_value = None
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_file_content",
            return_value="content",
        )
        client = Mock()
        client.set_prompt.return_value = client
        client.set_input.return_value = client
        client.parse.return_value = None
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.OpenAi",
            return_value=client,
        )
        mock_upsert = mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        result = sync.sync_file("p.md", "sha")

        assert result == sync.SyncStatus.ERRORED
        mock_upsert.assert_not_called()

    def test_dry_run_parses_but_does_not_upsert(self, mocker):
        """--dry-run runs the LLM but skips the DB write."""
        mock_qs = Mock()
        mock_qs.first.return_value = None
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_file_content",
            return_value="content",
        )
        parsed = Mock()
        parsed.model_dump_json.return_value = "{}"
        client = Mock()
        client.set_prompt.return_value = client
        client.set_input.return_value = client
        client.parse.return_value = parsed
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.OpenAi",
            return_value=client,
        )
        mock_upsert = mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        result = sync.sync_file("p.md", "sha", dry_run=True)

        assert result == sync.SyncStatus.WOULD_UPDATE
        mock_upsert.assert_not_called()

    def test_new_meeting_returns_created(self, mocker):
        """Meeting not previously in DB returns CREATED after upsert."""
        mock_qs = Mock()
        mock_qs.first.return_value = None
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_file_content",
            return_value="content",
        )
        client = Mock()
        client.set_prompt.return_value = client
        client.set_input.return_value = client
        client.parse.return_value = Mock()
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.OpenAi",
            return_value=client,
        )
        mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        result = sync.sync_file("p.md", "sha")

        assert result == sync.SyncStatus.CREATED

    @pytest.mark.parametrize(
        ("force", "dry_run"),
        [
            (False, False),
            (True, False),
            (False, True),
        ],
    )
    def test_blob_sha_mismatch_returns_errored_without_upsert(self, mocker, force, dry_run):
        """Mismatched raw bytes return ERRORED without calling OpenAI or upsert."""
        raw_a = b"meeting A\n"
        sha_a = sync.compute_git_blob_sha(raw_a)
        sha_b = sync.compute_git_blob_sha(b"meeting B\n")
        existing = Mock(source_checksum=sha_a)
        mock_qs = Mock()
        mock_qs.first.return_value = existing
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            return_value=Mock(ok=True, status_code=200, content=raw_a, text=raw_a.decode("utf-8")),
        )
        mock_openai = mocker.patch("apps.owasp.parsers.board_activity.sync.OpenAi")
        mock_upsert = mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        result = sync.sync_file("p.md", sha_b, force=force, dry_run=dry_run)

        assert result == sync.SyncStatus.ERRORED
        mock_openai.assert_not_called()
        mock_upsert.assert_not_called()

    def test_normal_sync_recovers_after_blob_sha_mismatch(self, mocker):
        """A later normal sync retries and updates once matching bytes are served."""
        raw_a = b"meeting A\n"
        raw_b = b"meeting B\n"
        sha_a = sync.compute_git_blob_sha(raw_a)
        sha_b = sync.compute_git_blob_sha(raw_b)
        existing = Mock(source_checksum=sha_a)
        mock_qs = Mock()
        mock_qs.first.return_value = existing
        mocker.patch(
            "apps.owasp.models.board_meeting.BoardMeeting.objects.filter",
            return_value=mock_qs,
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.requests.get",
            side_effect=[
                Mock(ok=True, status_code=200, content=raw_a, text=raw_a.decode("utf-8")),
                Mock(ok=True, status_code=200, content=raw_b, text=raw_b.decode("utf-8")),
            ],
        )
        parsed = Mock()
        client = Mock()
        client.set_prompt.return_value = client
        client.set_input.return_value = client
        client.parse.return_value = parsed
        mocker.patch("apps.owasp.parsers.board_activity.sync.OpenAi", return_value=client)
        mock_upsert = mocker.patch("apps.owasp.parsers.board_activity.sync.translator.upsert")

        first = sync.sync_file("p.md", sha_b)
        second = sync.sync_file("p.md", sha_b)

        assert first == sync.SyncStatus.ERRORED
        assert second == sync.SyncStatus.UPDATED
        mock_upsert.assert_called_once_with(parsed, source_path="p.md", source_checksum=sha_b)


class TestRun:
    """Tests for the top-level run function."""

    def test_returns_errored_when_tree_fetch_fails(self, mocker):
        """Tree fetch RequestException is caught and recorded as ERRORED."""
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_tree",
            side_effect=RequestException("boom"),
        )

        stats = sync.run()

        assert stats.counts == {sync.SyncStatus.ERRORED: 1}

    def test_aggregates_status_counts_across_files(self, mocker):
        """Per-file statuses are aggregated in SyncStats.counts."""
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_tree",
            return_value={
                "meetings-historical/2025/202501.md": "s1",
                "meetings-historical/2025/202502.md": "s2",
                "meetings-historical/2025/202503.md": "s3",
            },
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.sync_file",
            side_effect=[
                sync.SyncStatus.CREATED,
                sync.SyncStatus.UNCHANGED,
                sync.SyncStatus.CREATED,
            ],
        )

        stats = sync.run(year=2025)

        assert stats.counts == {
            sync.SyncStatus.CREATED: 2,
            sync.SyncStatus.UNCHANGED: 1,
        }

    def test_sync_file_exception_is_recorded_as_errored(self, mocker):
        """A per-file exception is caught and recorded as ERRORED without aborting."""
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.fetch_tree",
            return_value={"meetings-historical/2025/202501.md": "s1"},
        )
        mocker.patch(
            "apps.owasp.parsers.board_activity.sync.sync_file",
            side_effect=RuntimeError("bad"),
        )

        stats = sync.run(year=2025)

        assert stats.counts == {sync.SyncStatus.ERRORED: 1}
