"""Shared constants and helpers for ``fetch_nest_dump`` and ``upload_nest_dump``."""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

import boto3
from botocore import UNSIGNED
from botocore.config import Config

try:
    from sigstore.errors import Error as SigstoreError
    from sigstore.hashes import HashAlgorithm, Hashed
    from sigstore.models import Bundle
    from sigstore.verify import Verifier, policy
except ImportError:
    Verifier = None

if TYPE_CHECKING:
    from botocore.client import BaseClient

AWS_REGION = os.environ.get("AWS_REGION", "us-east-2")
NEST_DUMP_S3_OBJECT_KEY = "nest.dump"
NEST_DUMP_BUNDLE_SUFFIX = ".sigstore.json"
NEST_DUMP_BUNDLE_OBJECT_KEY = f"{NEST_DUMP_S3_OBJECT_KEY}{NEST_DUMP_BUNDLE_SUFFIX}"
SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID = "160885282306"

logger = logging.getLogger(__name__)


def public_fixture_client() -> BaseClient:
    """Use the same anonymous access as fixture consumers."""
    return boto3.client("s3", config=Config(signature_version=UNSIGNED), region_name=AWS_REGION)


def nest_dump_signing_identity() -> str:
    """Return the trusted signing identity, if configured."""
    return os.environ.get("NEST_DUMP_SIGNING_IDENTITY", "")


def verify_nest_dump(path: Path, bundle: Path, identity: str) -> bool:
    """Verify the archive against a trusted publisher using its Cosign bundle."""
    if Verifier is None:
        logger.error("Fixture verification requires the Poetry dev dependencies.")
        return False

    issuer = (
        os.environ.get("NEST_DUMP_SIGNING_ISSUER") or "https://token.actions.githubusercontent.com"
    )
    try:
        signature = Bundle.from_json(bundle.read_bytes())
        with path.open("rb") as archive:
            digest = hashlib.file_digest(archive, "sha256").digest()
        Verifier.production().verify_artifact(
            Hashed(algorithm=HashAlgorithm.SHA2_256, digest=digest),
            signature,
            policy.Identity(identity=identity, issuer=issuer),
        )
    except (SigstoreError, OSError, ValueError) as exc:
        logger.warning("nest.dump signature verification failed: %s", exc)
        return False
    return True


def backend_root() -> Path:
    """Return the ``backend/`` directory (parent of ``scripts/``)."""
    return Path(__file__).resolve().parent.parent


def nest_dump_path() -> Path:
    """Return the resolved path to ``backend/data/nest.dump``."""
    return (backend_root() / "data" / "nest.dump").resolve()


def shared_data_bucket() -> str:
    """Name of the shared public-data bucket (override with ``SHARED_DATA_BUCKET``)."""
    return os.environ.get("SHARED_DATA_BUCKET", "owasp-nest-shared-data")


def shared_data_bucket_owner_account_id() -> str:
    """Return the bucket owner account ID for ``ExpectedBucketOwner``."""
    return os.environ.get("SHARED_DATA_BUCKET_OWNER", SHARED_DATA_BUCKET_OWNER_ACCOUNT_ID)
