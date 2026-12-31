"""Upload ``data/nest.dump`` to the shared S3 bucket (signed; needs IAM ``s3:PutObject``).

Run from ``backend/`` with Poetry so boto3 resolves credentials from the host (e.g. ``~/.aws``).

Override bucket with ``SHARED_DATA_BUCKET`` (default ``owasp-nest-shared-data``).
"""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import ExitStack
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import boto3
from boto3.exceptions import RetriesExceededError, S3UploadFailedError
from botocore.exceptions import BotoCoreError, ClientError

from scripts.common import (
    AWS_REGION,
    NEST_DUMP_BUNDLE_OBJECT_KEY,
    NEST_DUMP_BUNDLE_SUFFIX,
    NEST_DUMP_S3_OBJECT_KEY,
    nest_dump_path,
    nest_dump_signing_identity,
    public_fixture_client,
    shared_data_bucket,
    shared_data_bucket_owner_account_id,
    verify_nest_dump,
)

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        default=str(nest_dump_path()),
        help="Path to nest.dump (default: backend/data/nest.dump)",
    )
    return parser.parse_args()


def main() -> int:
    """Upload the dump file to S3."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args()
    local_path = Path(args.path).resolve()
    bucket = shared_data_bucket()
    owner = shared_data_bucket_owner_account_id()
    signing_identity = nest_dump_signing_identity()

    if not local_path.is_file():
        logger.warning("Dump file not found: %s", local_path)
        return 1

    bundle = local_path.with_name(local_path.name + NEST_DUMP_BUNDLE_SUFFIX)
    if signing_identity and not bundle.is_file():
        logger.error("Signature bundle not found: %s", bundle)
        return 1

    upload_args = {
        "ServerSideEncryption": "AES256",
        "ExpectedBucketOwner": owner,
    }
    try:
        with ExitStack() as stack:
            archive = local_path
            if signing_identity:
                scratch = Path(stack.enter_context(TemporaryDirectory(prefix="nest-dump-upload-")))
                archive = scratch / local_path.name
                signature = scratch / bundle.name
                copyfile(local_path, archive)
                copyfile(bundle, signature)
                if not verify_nest_dump(archive, signature, signing_identity):
                    return 1

            client = boto3.client("s3", region_name=AWS_REGION)
            logger.info("Uploading %s -> s3://%s/%s", local_path, bucket, NEST_DUMP_S3_OBJECT_KEY)
            if signing_identity:
                client.put_object(
                    Body=signature.read_bytes(),
                    Bucket=bucket,
                    Key=NEST_DUMP_BUNDLE_OBJECT_KEY,
                    **upload_args,
                )
            client.upload_file(
                str(archive),
                bucket,
                NEST_DUMP_S3_OBJECT_KEY,
                ExtraArgs=upload_args,
            )
            if signing_identity:
                reader = public_fixture_client()
                for key, target in (
                    (NEST_DUMP_S3_OBJECT_KEY, archive),
                    (NEST_DUMP_BUNDLE_OBJECT_KEY, signature),
                ):
                    target.unlink()
                    reader.download_file(
                        bucket, key, str(target), ExtraArgs={"ExpectedBucketOwner": owner}
                    )
                if not verify_nest_dump(archive, signature, signing_identity):
                    logger.error("Published pair failed verification. Re-upload both files.")
                    return 1
    except (BotoCoreError, ClientError, OSError, RetriesExceededError, S3UploadFailedError) as exc:
        logger.warning("Upload failed: %s", exc)
        if signing_identity:
            logger.warning("Re-upload the dump and bundle together.")
        return 1

    logger.info("Upload complete.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
