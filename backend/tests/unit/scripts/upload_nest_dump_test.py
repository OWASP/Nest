import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import ClientError

from scripts import common, upload_nest_dump


class TestParseArgs:
    def test_default_path(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("scripts.common.backend_root", lambda: tmp_path)
        dump = tmp_path / "data" / "nest.dump"
        dump.parent.mkdir(parents=True)
        dump.write_bytes(b"d")
        monkeypatch.setattr(sys, "argv", ["upload_nest_dump.py"])
        ns = upload_nest_dump.parse_args()
        assert Path(ns.path).resolve() == dump.resolve()

    def test_custom_path(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        custom = tmp_path / "other.dump"
        custom.write_bytes(b"x")
        monkeypatch.setattr(sys, "argv", ["upload_nest_dump.py", str(custom)])
        ns = upload_nest_dump.parse_args()
        assert Path(ns.path).resolve() == custom.resolve()


class TestMain:
    @pytest.fixture(autouse=True)
    def clear_signing_identity(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("NEST_DUMP_SIGNING_IDENTITY", raising=False)

    @patch("scripts.upload_nest_dump.boto3.client")
    def test_missing_file_returns_1(self, mock_client: MagicMock) -> None:
        with patch(
            "scripts.upload_nest_dump.parse_args",
            return_value=Namespace(path="/nonexistent/nest.dump"),
        ):
            assert upload_nest_dump.main() == 1

        mock_client.assert_not_called()

    @patch("scripts.upload_nest_dump.boto3.client")
    def test_upload_success(self, mock_client: MagicMock, tmp_path: Path) -> None:
        dump = tmp_path / "nest.dump"
        dump.write_bytes(b"data")
        with patch(
            "scripts.upload_nest_dump.parse_args",
            return_value=Namespace(path=str(dump)),
        ):
            assert upload_nest_dump.main() == 0
        mock_client.return_value.upload_file.assert_called_once_with(
            str(dump),
            "owasp-nest-shared-data",
            "nest.dump",
            ExtraArgs={
                "ServerSideEncryption": "AES256",
                "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
            },
        )

    @patch("scripts.upload_nest_dump.boto3.client")
    def test_upload_respects_bucket_env(
        self,
        mock_client: MagicMock,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("SHARED_DATA_BUCKET", "env-bucket")
        dump = tmp_path / "nest.dump"
        dump.write_bytes(b"1")
        with patch(
            "scripts.upload_nest_dump.parse_args",
            return_value=Namespace(path=str(dump)),
        ):
            assert upload_nest_dump.main() == 0
        mock_client.return_value.upload_file.assert_called_once_with(
            str(dump),
            "env-bucket",
            "nest.dump",
            ExtraArgs={
                "ServerSideEncryption": "AES256",
                "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
            },
        )

    @patch("scripts.upload_nest_dump.boto3.client")
    def test_upload_failure_returns_1(self, mock_client: MagicMock, tmp_path: Path) -> None:
        dump = tmp_path / "nest.dump"
        dump.write_bytes(b"1")
        mock_client.return_value.upload_file.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}},
            "PutObject",
        )
        with patch(
            "scripts.upload_nest_dump.parse_args",
            return_value=Namespace(path=str(dump)),
        ):
            assert upload_nest_dump.main() == 1


class TestSignedUpload:
    identity = "https://github.com/OWASP/Nest/.github/workflows/publish.yml@refs/heads/main"

    @pytest.fixture
    def dump(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.setenv("NEST_DUMP_SIGNING_IDENTITY", self.identity)
        path = tmp_path / "fixture.dump"
        path.write_bytes(b"data")
        monkeypatch.setattr(upload_nest_dump, "parse_args", lambda: Namespace(path=str(path)))
        return path

    @pytest.mark.parametrize("matches", [True, False])
    def test_checks_published_pair(
        self, dump: Path, caplog: pytest.LogCaptureFixture, matches: bool
    ) -> None:
        dump.with_suffix(".dump.sigstore.json").write_bytes(b"bundle data")
        owner = common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID

        def download(bucket: str, key: str, path: str, **kwargs: object) -> None:
            assert bucket == "owasp-nest-shared-data"
            assert kwargs == {"ExtraArgs": {"ExpectedBucketOwner": owner}}
            objects = {
                "nest.dump": b"data" if matches else b"other archive",
                "nest.dump.sigstore.json": b"bundle data",
            }
            Path(path).write_bytes(objects[key])

        def verify(archive: Path, signature: Path, identity: str) -> bool:
            assert identity == self.identity
            assert signature.read_bytes() == b"bundle data"
            return archive.read_bytes() == b"data"

        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", side_effect=verify) as verifier,
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            s3 = client.return_value
            s3.download_file.side_effect = download
            assert upload_nest_dump.main() == (0 if matches else 1)

        assert verifier.call_count == 2
        s3.put_object.assert_called_once_with(
            Body=b"bundle data",
            Bucket="owasp-nest-shared-data",
            Key="nest.dump.sigstore.json",
            ServerSideEncryption="AES256",
            ExpectedBucketOwner=owner,
        )
        assert s3.upload_file.call_args.args[1:] == ("owasp-nest-shared-data", "nest.dump")
        assert s3.upload_file.call_args.kwargs["ExtraArgs"] == {
            "ServerSideEncryption": "AES256",
            "ExpectedBucketOwner": owner,
        }
        assert [call[0] for call in s3.method_calls] == [
            "put_object",
            "upload_file",
            "download_file",
            "download_file",
        ]
        if not matches:
            assert "Re-upload" in caplog.text

    @pytest.mark.parametrize("bundle_exists", [True, False])
    def test_rejects_missing_or_invalid_bundle_before_upload(
        self, dump: Path, bundle_exists: bool
    ) -> None:
        if bundle_exists:
            dump.with_suffix(".dump.sigstore.json").write_bytes(b"invalid signature")
        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", return_value=False) as verify,
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            assert upload_nest_dump.main() == 1
        client.assert_not_called()
        if bundle_exists:
            verify.assert_called_once()
        else:
            verify.assert_not_called()

    def test_publishes_only_the_bytes_that_were_verified(self, dump: Path) -> None:
        bundle = dump.with_suffix(".dump.sigstore.json")
        bundle.write_bytes(b"original signature")
        uploaded_archives = []

        def verify(archive: Path, signature: Path, _identity: str) -> bool:
            assert archive.read_bytes() == b"data"
            assert signature.read_bytes() == b"original signature"
            dump.write_bytes(b"changed archive")
            bundle.write_bytes(b"changed signature")
            return True

        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", side_effect=verify),
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            s3 = client.return_value

            def download(_bucket: str, key: str, path: str, **_kwargs: object) -> None:
                Path(path).write_bytes(b"data" if key == "nest.dump" else b"original signature")

            s3.download_file.side_effect = download
            s3.upload_file.side_effect = lambda path, *_args, **_kwargs: uploaded_archives.append(
                Path(path).read_bytes()
            )

            assert upload_nest_dump.main() == 0

        assert uploaded_archives == [b"data"]
        assert s3.put_object.call_args.kwargs["Body"] == b"original signature"
        assert not Path(s3.upload_file.call_args.args[0]).exists()

    def test_signed_archive_upload_failure_returns_1(
        self, dump: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        dump.with_suffix(".dump.sigstore.json").write_bytes(b"bundle")
        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", return_value=True),
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            s3 = client.return_value
            s3.upload_file.side_effect = S3UploadFailedError("fixture write failed")

            assert upload_nest_dump.main() == 1

        assert "Re-upload" in caplog.text
        assert "Upload failed: fixture write failed" in caplog.text
        assert [call[0] for call in s3.method_calls] == ["put_object", "upload_file"]
        assert not Path(s3.upload_file.call_args.args[0]).exists()
