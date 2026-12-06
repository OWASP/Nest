"""Download ``data/nest.dump`` from S3 when the remote ETag differs from the last run.

Uses anonymous (unsigned) S3 access - the object must allow public ``GetObject``.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from scripts.common import (
    AWS_REGION,
    NEST_DUMP_BUNDLE_OBJECT_KEY,
    NEST_DUMP_BUNDLE_VERSION_METADATA,
    NEST_DUMP_S3_OBJECT_KEY,
    nest_dump_path,
    nest_dump_signing_identity,
    shared_data_bucket,
    shared_data_bucket_owner_account_id,
    verify_nest_dump,
)

logger = logging.getLogger(__name__)


def strip_etag_quotes(etag: str) -> str:
    """Normalize S3 ETag values (strip quotes and whitespace)."""
    return etag.strip().strip('"')


def load_local_etag(path: Path) -> str | None:
    """Return stored ETag text if ``path`` exists, else ``None``."""
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").strip()


def main() -> int:
    """Fetch ``nest.dump`` from S3 if missing or ETag changed."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    target = nest_dump_path()
    etag_path = Path(str(target) + ".etag")
    bucket = shared_data_bucket()
    owner = shared_data_bucket_owner_account_id()
    signing_identity = nest_dump_signing_identity()

    client = boto3.client(
        "s3",
        config=Config(signature_version=UNSIGNED),
        region_name=AWS_REGION,
    )

    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        probe = client.get_object(
            Bucket=bucket,
            Key=NEST_DUMP_S3_OBJECT_KEY,
            Range="bytes=0-0",
            ExpectedBucketOwner=owner,
        )
        with probe["Body"] as stream:
            stream.read()
    except (BotoCoreError, ClientError) as exc:
        logger.warning("Failed to read S3 object metadata: %s", exc)
        return 1

    remote_etag = strip_etag_quotes(probe["ETag"])
    local_etag = load_local_etag(etag_path)

    cached = target.is_file() and local_etag == remote_etag
    if cached and not signing_identity:
        logger.info("nest.dump is up to date (ETag matches).")
        return 0

    bundle_version = probe.get("Metadata", {}).get(NEST_DUMP_BUNDLE_VERSION_METADATA)
    if signing_identity and not bundle_version:
        logger.error("nest.dump is missing its signature bundle version.")
        return 1

    with TemporaryDirectory(dir=target.parent, prefix=f"{target.name}.") as scratch:
        bundle = Path(scratch) / PurePosixPath(NEST_DUMP_BUNDLE_OBJECT_KEY).name
        candidate = target if cached else Path(scratch) / target.name
        try:
            if signing_identity:
                client.download_file(
                    bucket,
                    NEST_DUMP_BUNDLE_OBJECT_KEY,
                    str(bundle),
                    ExtraArgs={"ExpectedBucketOwner": owner, "VersionId": bundle_version},
                )
            if not cached:
                logger.info(
                    "Downloading s3://%s/%s -> %s", bucket, NEST_DUMP_S3_OBJECT_KEY, target
                )
                client.download_file(
                    bucket,
                    NEST_DUMP_S3_OBJECT_KEY,
                    str(candidate),
                    ExtraArgs={"ExpectedBucketOwner": owner},
                )
        except (BotoCoreError, ClientError, OSError) as exc:
            logger.warning("Failed to download nest.dump or its signature bundle: %s", exc)
            return 1

        if signing_identity and not verify_nest_dump(candidate, bundle, signing_identity):
            return 1

        if cached:
            logger.info("nest.dump is up to date (ETag matches).")
        else:
            candidate.replace(target)
            candidate_etag = Path(scratch) / etag_path.name
            candidate_etag.write_text(remote_etag, encoding="utf-8")
            candidate_etag.replace(etag_path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
