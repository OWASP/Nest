from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from scripts import common, fetch_nest_dump


def _write_download(_bucket: str, key: str, path: str, **_kwargs: object) -> None:
    Path(path).write_bytes(key.encode())


class TestStripEtagQuotes:
    def test_strips_quotes_and_whitespace(self) -> None:
        assert fetch_nest_dump.strip_etag_quotes('  "abc"  ') == "abc"

    def test_no_quotes(self) -> None:
        assert fetch_nest_dump.strip_etag_quotes("xyz") == "xyz"


class TestLoadLocalEtag:
    def test_missing_returns_none(self, tmp_path: Path) -> None:
        assert fetch_nest_dump.load_local_etag(tmp_path / "missing.etag") is None

    def test_reads_file(self, tmp_path: Path) -> None:
        path = tmp_path / "x.etag"
        path.write_text("etag1\n", encoding="utf-8")
        assert fetch_nest_dump.load_local_etag(path) == "etag1"


def _mock_probe_body() -> MagicMock:
    body = MagicMock()
    body.__enter__.return_value.read.return_value = b"x"
    body.__exit__.return_value = None
    return body


class TestMain:
    @pytest.fixture(autouse=True)
    def clear_signing_identity(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("NEST_DUMP_SIGNING_IDENTITY", raising=False)

    @patch("scripts.fetch_nest_dump.boto3.client")
    def test_probe_failure_returns_1(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "data").mkdir()
        mock_client.return_value.get_object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey"}},
            "GetObject",
        )
        with patch("scripts.common.backend_root", return_value=tmp_path):
            assert fetch_nest_dump.main() == 1

    @patch("scripts.fetch_nest_dump.boto3.client")
    def test_skips_download_when_etag_matches(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
    ) -> None:
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        target = data_dir / "nest.dump"
        target.write_bytes(b"existing")
        etag_path = tmp_path / "data" / "nest.dump.etag"
        etag_path.write_text("same-etag", encoding="utf-8")
        mock_client.return_value.get_object.return_value = {
            "ETag": '"same-etag"',
            "Body": _mock_probe_body(),
        }
        with (
            patch("scripts.common.backend_root", return_value=tmp_path),
            patch("scripts.fetch_nest_dump.TemporaryDirectory", side_effect=PermissionError),
        ):
            assert fetch_nest_dump.main() == 0
        mock_client.return_value.download_file.assert_not_called()

    @patch("scripts.fetch_nest_dump.boto3.client")
    def test_downloads_when_missing_file(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "data").mkdir()
        mock_client.return_value.get_object.return_value = {
            "ETag": '"remote-1"',
            "Body": _mock_probe_body(),
        }
        mock_client.return_value.download_file.side_effect = _write_download
        with patch("scripts.common.backend_root", return_value=tmp_path):
            assert fetch_nest_dump.main() == 0
        mock_client.return_value.get_object.assert_called_once()
        assert (
            mock_client.return_value.get_object.call_args.kwargs["ExpectedBucketOwner"]
            == common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID
        )
        mock_client.return_value.download_file.assert_called_once()
        args = mock_client.return_value.download_file.call_args[0]
        assert args[0] == "owasp-nest-shared-data"
        assert args[1] == "nest.dump"
        assert Path(args[2]).name == "nest.dump"
        assert Path(args[2]).parent.parent == tmp_path / "data"
        assert (tmp_path / "data" / "nest.dump").read_bytes() == b"nest.dump"
        assert mock_client.return_value.download_file.call_args.kwargs["ExtraArgs"] == {
            "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
        }
        etag_path = tmp_path / "data" / "nest.dump.etag"
        assert etag_path.read_text(encoding="utf-8") == "remote-1"

    @patch("scripts.fetch_nest_dump.boto3.client")
    def test_downloads_when_local_etag_differs(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
    ) -> None:
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        target = data_dir / "nest.dump"
        target.write_bytes(b"stale")
        etag_path = tmp_path / "data" / "nest.dump.etag"
        etag_path.write_text("old-etag", encoding="utf-8")
        mock_client.return_value.get_object.return_value = {
            "ETag": '"new-etag"',
            "Body": _mock_probe_body(),
        }
        mock_client.return_value.download_file.side_effect = _write_download
        with patch("scripts.common.backend_root", return_value=tmp_path):
            assert fetch_nest_dump.main() == 0
        mock_client.return_value.download_file.assert_called_once()
        assert etag_path.read_text(encoding="utf-8") == "new-etag"

    @patch("scripts.fetch_nest_dump.boto3.client")
    def test_download_failure_returns_1(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "data").mkdir()
        mock_client.return_value.get_object.return_value = {
            "ETag": '"v2"',
            "Body": _mock_probe_body(),
        }
        mock_client.return_value.download_file.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}},
            "GetObject",
        )
        with patch("scripts.common.backend_root", return_value=tmp_path):
            assert fetch_nest_dump.main() == 1


class TestSignedFetch:
    identity = "https://github.com/OWASP/Nest/.github/workflows/publish.yml@refs/heads/main"

    @pytest.fixture(autouse=True)
    def configure_signing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("NEST_DUMP_SIGNING_IDENTITY", self.identity)
        monkeypatch.setattr(common, "backend_root", lambda: tmp_path)

    @pytest.fixture
    def s3(self) -> Iterator[MagicMock]:
        with patch("scripts.fetch_nest_dump.boto3.client") as client:
            s3 = client.return_value
            s3.get_object.return_value = {
                "Body": _mock_probe_body(),
                "ETag": '"current"',
                "VersionId": "archive-v1",
                "Metadata": {"signature-version": "bundle-v1"},
            }
            s3.download_file.side_effect = _write_download
            yield s3

    @pytest.mark.parametrize(
        ("cached", "verified"), [(False, True), (False, False), (True, True), (True, False)]
    )
    def test_only_returns_success_for_verified_fixture(
        self, s3: MagicMock, cached: bool, verified: bool
    ) -> None:
        target = common.nest_dump_path()
        target.parent.mkdir()
        target.write_bytes(b"cached data")
        etag_path = target.with_suffix(".dump.etag")
        etag_path.write_text("current" if cached else "previous", encoding="utf-8")

        def verify(path: Path, bundle: Path, identity: str) -> bool:
            assert path.read_bytes() == (b"cached data" if cached else b"nest.dump")
            assert bundle.read_bytes() == b"signatures/nest.dump.sigstore.json"
            assert identity == self.identity
            return verified

        with patch("scripts.fetch_nest_dump.verify_nest_dump", side_effect=verify) as verifier:
            assert fetch_nest_dump.main() == (0 if verified else 1)
        verifier.assert_called_once()
        assert s3.download_file.call_count == (1 if cached else 2)
        assert s3.download_file.call_args_list[0].args[1] == "signatures/nest.dump.sigstore.json"
        assert s3.download_file.call_args_list[0].kwargs["ExtraArgs"] == {
            "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
            "VersionId": "bundle-v1",
        }
        if not cached:
            assert s3.download_file.call_args_list[1].kwargs["ExtraArgs"] == {
                "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
                "VersionId": "archive-v1",
            }
        assert target.read_bytes() == (b"nest.dump" if verified and not cached else b"cached data")
        assert etag_path.read_text(encoding="utf-8") == (
            "current" if cached or verified else "previous"
        )

    def test_requires_bundle_version_even_on_cache_hit(
        self, s3: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        archive = common.nest_dump_path()
        archive.parent.mkdir()
        archive.write_bytes(b"cached data")
        archive.with_suffix(".dump.etag").write_text("current", encoding="utf-8")
        s3.get_object.return_value["Metadata"] = {}

        assert fetch_nest_dump.main() == 1
        assert "missing its signature bundle version" in caplog.text
        s3.download_file.assert_not_called()

    @pytest.mark.parametrize("version", [None, "", "null"])
    def test_uncached_signed_fetch_requires_an_archive_version(
        self, s3: MagicMock, caplog: pytest.LogCaptureFixture, version: str | None
    ) -> None:
        s3.get_object.return_value["VersionId"] = version
        assert fetch_nest_dump.main() == 1
        assert "missing its S3 archive version" in caplog.text
        s3.download_file.assert_not_called()

    @pytest.mark.parametrize("verified", [True, False])
    def test_stream_uses_the_verified_snapshot(self, s3: MagicMock, verified: bool) -> None:
        target = common.nest_dump_path()
        target.parent.mkdir()
        target.write_bytes(b"cached")
        target.with_suffix(".dump.etag").write_text("current", encoding="utf-8")
        output = BytesIO()

        def verify(path: Path, _bundle: Path, _identity: str) -> bool:
            assert path.read_bytes() == b"cached"
            replacement = target.with_suffix(".new")
            replacement.write_bytes(b"concurrent fetch")
            replacement.replace(target)
            return verified

        with patch("scripts.fetch_nest_dump.verify_nest_dump", side_effect=verify):
            assert fetch_nest_dump.main(output=output) == (0 if verified else 1)

        assert output.getvalue() == (b"cached" if verified else b"")
        assert target.read_bytes() == b"concurrent fetch"
        s3.download_file.assert_called_once()

    def test_fresh_stream_leaves_custom_cache_intact(self, s3: MagicMock) -> None:
        target = common.nest_dump_path()
        target.parent.mkdir()
        target.write_bytes(b"custom fixture")
        etag = target.with_suffix(".dump.etag")
        etag.write_text("current", encoding="utf-8")
        output = BytesIO()

        with patch("scripts.fetch_nest_dump.verify_nest_dump", return_value=True):
            assert fetch_nest_dump.main(output=output, fresh=True) == 0

        assert output.getvalue() == b"nest.dump"
        assert target.read_bytes() == b"custom fixture"
        assert etag.read_text(encoding="utf-8") == "current"
        assert s3.download_file.call_args.kwargs["ExtraArgs"]["VersionId"] == "archive-v1"

    def test_download_failure_for_missing_bundle_stops_fetch(
        self, s3: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        s3.download_file.side_effect = ClientError(
            {"Error": {"Code": "NoSuchVersion"}}, "GetObject"
        )

        assert fetch_nest_dump.main() == 1
        assert "Failed to download nest.dump or its signature bundle" in caplog.text
        s3.download_file.assert_called_once()
        assert s3.download_file.call_args.args[1] == "signatures/nest.dump.sigstore.json"
        assert not common.nest_dump_path().exists()
