"""S3-compatible object storage and a local cache of immutable objects."""

import os
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

_NOT_FOUND_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_CHUNK_BYTES = 1024 * 1024
_TMP_SUFFIX = ".part"


class ObjectNotFoundError(Exception):
    """Raised when an object key does not exist."""


@dataclass(frozen=True)
class StoredObject:
    """An object of the bucket.

    Attributes:
        key: Object key.
        size: Size in bytes.
        modified: Last modification time.
    """

    key: str
    size: int
    modified: datetime


class ObjectStore:
    """Read and write objects of one bucket."""

    def __init__(
        self, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str
    ) -> None:
        """Create a client for a bucket.

        Args:
            endpoint: S3 endpoint URL.
            access_key: Access key id.
            secret_key: Secret access key.
            bucket: Bucket name.
            region: Region name used in request signatures.
        """
        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
        )

    def ensure_bucket(self) -> None:
        """Create the bucket when it does not exist."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in _NOT_FOUND_CODES:
                raise
            self._client.create_bucket(Bucket=self._bucket)

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        """Store bytes under a key.

        Args:
            key: Object key.
            data: Object content.
            content_type: MIME type.
        """
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        """Upload a local file under a key.

        Args:
            key: Object key.
            path: Local file.
            content_type: MIME type.
        """
        self._client.upload_file(
            str(path), self._bucket, key, ExtraArgs={"ContentType": content_type}
        )

    def get_bytes(self, key: str) -> bytes:
        """Return the content of an object.

        Raises:
            ObjectNotFoundError: If the key does not exist.
        """
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            raise self._translate(exc, key) from exc
        return response["Body"].read()

    def stream(self, key: str) -> tuple[Iterator[bytes], str]:
        """Open an object for reading in chunks.

        Returns:
            Chunks of the content and the stored content type.

        Raises:
            ObjectNotFoundError: If the key does not exist.
        """
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            raise self._translate(exc, key) from exc
        return response["Body"].iter_chunks(_CHUNK_BYTES), response["ContentType"]

    def download(self, key: str, path: Path) -> None:
        """Download an object to a local file, replacing it atomically.

        Args:
            key: Object key.
            path: Destination file; parent directories are created.

        Raises:
            ObjectNotFoundError: If the key does not exist.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.{threading.get_ident()}{_TMP_SUFFIX}")
        try:
            self._client.download_file(self._bucket, key, str(temporary))
        except ClientError as exc:
            temporary.unlink(missing_ok=True)
            raise self._translate(exc, key) from exc
        os.replace(temporary, path)

    def copy(self, source_key: str, target_key: str) -> None:
        """Copy an object to another key.

        Raises:
            ObjectNotFoundError: If the source key does not exist.
        """
        try:
            self._client.copy_object(
                Bucket=self._bucket,
                Key=target_key,
                CopySource={"Bucket": self._bucket, "Key": source_key},
            )
        except ClientError as exc:
            raise self._translate(exc, source_key) from exc

    def delete(self, key: str) -> None:
        """Delete an object; deleting a missing key succeeds."""
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def list(self, prefix: str) -> list[StoredObject]:
        """Return every object whose key starts with a prefix, in key order."""
        paginator = self._client.get_paginator("list_objects_v2")
        return [
            StoredObject(key=item["Key"], size=item["Size"], modified=item["LastModified"])
            for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix)
            for item in page.get("Contents", [])
        ]

    def delete_prefix(self, prefix: str) -> None:
        """Delete every object whose key starts with a prefix."""
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if keys:
                self._client.delete_objects(Bucket=self._bucket, Delete={"Objects": keys})

    @staticmethod
    def _translate(exc: ClientError, key: str) -> Exception:
        """Return ``ObjectNotFoundError`` for missing keys, otherwise the original error."""
        if exc.response.get("Error", {}).get("Code") in _NOT_FOUND_CODES:
            return ObjectNotFoundError(f"Object {key} not found")
        return exc


class ObjectCache:
    """Local copies of immutable objects, downloaded on first use."""

    def __init__(self, store: ObjectStore, root: Path) -> None:
        """Create a cache.

        Args:
            store: Object store.
            root: Local directory holding the copies.
        """
        self._store = store
        self._root = root
        self._lock = threading.Lock()
        self._key_locks: dict[str, threading.Lock] = {}

    def path(self, key: str) -> Path:
        """Return the local copy of an object, downloading it when absent.

        Args:
            key: Object key of an object that never changes.

        Returns:
            Local file path.

        Raises:
            ObjectNotFoundError: If the key does not exist.
        """
        target = self._root / key
        if target.exists():
            return target
        with self._lock:
            key_lock = self._key_locks.setdefault(key, threading.Lock())
        with key_lock:
            if not target.exists():
                self._store.download(key, target)
        return target

    def add(self, key: str, path: Path) -> None:
        """Place a local file into the cache under a key after it was uploaded.

        Args:
            key: Object key.
            path: File with the object content; it is moved into the cache.
        """
        target = self._root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, target)
