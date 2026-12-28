import hashlib
from pathlib import Path
from unittest.mock import patch

import pytest
from botocore import UNSIGNED
from sigstore.errors import VerificationError
from sigstore.hashes import HashAlgorithm, Hashed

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
    @pytest.mark.parametrize("issuer", ["", "https://accounts.google.com"])
    def test_checks_digest_signer_and_issuer(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, issuer: str
    ) -> None:
        monkeypatch.setenv("NEST_DUMP_SIGNING_ISSUER", issuer)
        archive = tmp_path / "nest.dump"
        archive.write_bytes(b"fixture")
        bundle = tmp_path / "nest.dump.sigstore.json"
        bundle.write_bytes(b"signature")
        with (
            patch("scripts.common.Bundle.from_json") as parse,
            patch("scripts.common.policy.Identity") as identity,
            patch("scripts.common.Verifier.production") as production,
        ):
            assert common.verify_nest_dump(archive, bundle, "publisher")
            parse.assert_called_once_with(b"signature")
            identity.assert_called_once_with(
                identity="publisher",
                issuer=issuer or "https://token.actions.githubusercontent.com",
            )
            verify = production.return_value.verify_artifact
            verify.assert_called_once_with(
                Hashed(
                    algorithm=HashAlgorithm.SHA2_256, digest=hashlib.sha256(b"fixture").digest()
                ),
                parse.return_value,
                identity.return_value,
            )
            verify.side_effect = VerificationError("invalid signature")
            assert not common.verify_nest_dump(archive, bundle, "publisher")

    def test_rejects_missing_or_malformed_bundle(self, tmp_path: Path) -> None:
        archive = tmp_path / "nest.dump"
        archive.write_bytes(b"fixture")
        bundle = tmp_path / "nest.dump.sigstore.json"
        with patch("scripts.common.Verifier.production") as production:
            assert not common.verify_nest_dump(archive, bundle, "publisher")
            bundle.write_bytes(b"not JSON")
            assert not common.verify_nest_dump(archive, bundle, "publisher")
            production.assert_not_called()

    def test_missing_dev_dependency_fails_closed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(common, "Verifier", None)
        assert not common.verify_nest_dump(Path("archive"), Path("bundle"), "publisher")
