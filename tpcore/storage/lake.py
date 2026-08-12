"""
Object-store client for the lakehouse.

One place that knows how to talk to MinIO. Handles the medallion layout:
raw payloads land in bronze/, and after processing files are moved to
_processed/ or _failed/. Everything else in the platform calls these
helpers instead of constructing boto3 clients itself.
"""

import io
import json
import datetime

import boto3
from botocore.client import Config as BotoConfig

from tpcore.config.settings import Storage


def client():
    """Create a boto3 S3 client pointed at MinIO.

    Note: the endpoint host must not contain underscores — botocore rejects
    them. Use the compose service name 'minio' (no underscores).
    """
    return boto3.client(
        "s3",
        endpoint_url=Storage.ENDPOINT,
        aws_access_key_id=Storage.ACCESS_KEY,
        aws_secret_access_key=Storage.SECRET_KEY,
        config=BotoConfig(signature_version="s3v4"),
        region_name=Storage.REGION,
    )


def ensure_bucket(s3=None):
    """Create the lake bucket if it doesn't exist."""
    s3 = s3 or client()
    try:
        s3.head_bucket(Bucket=Storage.BUCKET)
    except Exception:
        s3.create_bucket(Bucket=Storage.BUCKET)
    return s3


def put_bronze(payload: dict, source: str, s3=None) -> str:
    """Write one raw payload to the bronze layer, return its key."""
    s3 = s3 or client()
    ts = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%S_%f")
    key = f"{Storage.BRONZE}{source}/{source}_{ts}.json"
    s3.put_object(
        Bucket=Storage.BUCKET,
        Key=key,
        Body=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType="application/json",
    )
    return key


def list_bronze(s3=None):
    """List unprocessed bronze files (keys)."""
    s3 = s3 or client()
    resp = s3.list_objects_v2(Bucket=Storage.BUCKET, Prefix=Storage.BRONZE)
    return [o["Key"] for o in resp.get("Contents", []) if not o["Key"].endswith("/")]


def read_json(key: str, s3=None) -> dict:
    s3 = s3 or client()
    body = s3.get_object(Bucket=Storage.BUCKET, Key=key)["Body"].read()
    return json.loads(body.decode("utf-8"))


def move(key: str, dest_prefix: str, s3=None) -> str:
    """Move a file within the bucket (copy + delete). Returns new key.

    Preserves the source sub-folder so _processed/ and _failed/ stay tidy:
      bronze/bdjobs/x.json -> _processed/bdjobs/x.json
    """
    s3 = s3 or client()
    tail = key[len(Storage.BRONZE):] if key.startswith(Storage.BRONZE) else key.split("/")[-1]
    dest_key = dest_prefix + tail
    s3.copy_object(Bucket=Storage.BUCKET,
                   CopySource={"Bucket": Storage.BUCKET, "Key": key},
                   Key=dest_key)
    s3.delete_object(Bucket=Storage.BUCKET, Key=key)
    return dest_key
