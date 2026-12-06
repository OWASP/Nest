import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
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

    @pytest.mark.parametrize("bundle_version", ["v1", None])
    def test_publishes_archive_only_with_verified_bundle_version(
        self, dump: Path, bundle_version: str | None
    ) -> None:
        bundle = dump.with_suffix(".dump.sigstore.json")
        bundle.write_bytes(b"bundle data")
        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", return_value=True) as verify,
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            s3 = client.return_value
            s3.put_object.return_value = {"VersionId": bundle_version}
            assert upload_nest_dump.main() == (0 if bundle_version else 1)

        verify.assert_called_once_with(dump, bundle, self.identity)
        s3.put_object.assert_called_once_with(
            Body=b"bundle data",
            Bucket="owasp-nest-shared-data",
            Key="nest.dump.sigstore.json",
            ServerSideEncryption="AES256",
            ExpectedBucketOwner=common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
        )
        if bundle_version:
            s3.upload_file.assert_called_once_with(
                str(dump),
                "owasp-nest-shared-data",
                "nest.dump",
                ExtraArgs={
                    "ServerSideEncryption": "AES256",
                    "ExpectedBucketOwner": common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID,
                    "Metadata": {"signature-version": bundle_version},
                },
            )
            assert [call[0] for call in s3.method_calls] == ["put_object", "upload_file"]
        else:
            s3.upload_file.assert_not_called()

    @pytest.mark.parametrize("bundle_exists", [True, False])
    def test_rejects_missing_or_invalid_bundle_before_upload(
        self, dump: Path, bundle_exists: bool
    ) -> None:
        if bundle_exists:
            dump.with_suffix(".dump.sigstore.json").write_bytes(b"invalid signature")
        with (
            patch("scripts.upload_nest_dump.verify_nest_dump", return_value=False),
            patch("scripts.upload_nest_dump.boto3.client") as client,
        ):
            assert upload_nest_dump.main() == 1
        client.assert_not_called()
