import sys
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired
from unittest.mock import patch

import pytest
from botocore import UNSIGNED

from scripts import common


def test_public_fixture_client_uses_unsigned_s3_requests() -> None:
    with patch("scripts.common.boto3.client") as client:
        assert common.public_fixture_client() is client.return_value

    client.assert_called_once()
    assert client.call_args.args == ("s3",)
    assert client.call_args.kwargs["config"].signature_version is UNSIGNED
    assert client.call_args.kwargs["region_name"] == common.AWS_REGION


class TestSharedDataBucket:
    def test_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("SHARED_DATA_BUCKET", raising=False)
        assert common.shared_data_bucket() == "owasp-nest-shared-data"

    def test_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SHARED_DATA_BUCKET", "my-bucket")
        assert common.shared_data_bucket() == "my-bucket"


class TestSharedDataBucketOwner:
    def test_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("SHARED_DATA_BUCKET_OWNER", raising=False)
        assert (
            common.shared_data_bucket_owner_account_id()
            == common.SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID
        )

    def test_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SHARED_DATA_BUCKET_OWNER", "999888777666")
        assert common.shared_data_bucket_owner_account_id() == "999888777666"


class TestBackendRoot:
    def test_points_at_tree_containing_scripts(self) -> None:
        root = common.backend_root()
        assert (root / "scripts" / "common.py").is_file()


class TestVerifyNestDump:
    @pytest.fixture(autouse=True)
    def cosign_on_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(common, "which", lambda _: "/usr/local/bin/cosign")

    @pytest.mark.parametrize("issuer", ["", "https://accounts.google.com"])
    def test_checks_exact_signer_and_issuer(
        self, monkeypatch: pytest.MonkeyPatch, issuer: str
    ) -> None:
        monkeypatch.setenv("NEST_DUMP_SIGNING_ISSUER", issuer)
        with patch("scripts.common.run") as run:
            assert common.verify_nest_dump(Path("archive"), Path("bundle"), "expected-signer")
        run.assert_called_once_with(
            [
                "/usr/local/bin/cosign",
                "verify-blob",
                "--certificate-identity",
                "expected-signer",
                "--certificate-oidc-issuer",
                issuer or "https://token.actions.githubusercontent.com",
                "--bundle",
                "bundle",
                "archive",
            ],
            check=True,
            stdout=sys.stderr,
            timeout=120,
        )

    @pytest.mark.parametrize(
        "error",
        [
            CalledProcessError(1, "cosign"),
            FileNotFoundError("cosign"),
            TimeoutExpired("cosign", 120),
        ],
    )
    def test_verification_failure(
        self, error: Exception, caplog: pytest.LogCaptureFixture
    ) -> None:
        with patch("scripts.common.run", side_effect=error):
            assert not common.verify_nest_dump(Path("archive"), Path("bundle"), "expected-signer")
        assert "nest.dump signature verification failed" in caplog.text

    def test_requires_cosign(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(common, "which", lambda _: None)
        with patch("scripts.common.run") as run:
            assert not common.verify_nest_dump(Path("archive"), Path("bundle"), "expected-signer")
        run.assert_not_called()
