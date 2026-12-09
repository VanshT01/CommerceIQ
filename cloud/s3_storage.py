"""Optional AWS S3 storage for raw files and Parquet exports.

Disabled unless COMMERCEIQ_S3_BUCKET is set; the local filesystem is always the default and the
pipeline never requires AWS. Credentials come from the standard boto3 chain (env vars, ~/.aws,
SSO, instance role) - nothing is read from or written to the repository.

Uploads are idempotent: an object whose stored sha256 metadata equals the local file's checksum is
skipped. Every upload sets server-side encryption (SSE-S3) and records the checksum as metadata.

    python -m cloud.s3_storage upload --what raw|processed [--dry-run]
    python -m cloud.s3_storage download --what raw --dest data/raw
    python -m cloud.s3_storage verify --what processed

Status: implemented and unit-tested against botocore's Stubber; NOT executed against a real AWS
account (no bucket was created - that would need the owner's approval and credentials).
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from pathlib import Path

from commerceiq.config import get_settings
from commerceiq.logging import get_logger
from ingestion.download_data import sha256_file

log = get_logger("cloud.s3")


@dataclass(frozen=True)
class S3Config:
    bucket: str
    prefix: str = "commerceiq"
    region: str | None = None

    @classmethod
    def from_env(cls) -> S3Config | None:
        bucket = os.getenv("COMMERCEIQ_S3_BUCKET")
        if not bucket:
            return None
        return cls(bucket=bucket, prefix=os.getenv("COMMERCEIQ_S3_PREFIX", "commerceiq").strip("/"),
                   region=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"))

    def key(self, area: str, relative: str) -> str:
        return f"{self.prefix}/{area}/{relative}".replace("//", "/")


class S3Storage:
    def __init__(self, config: S3Config, client=None):
        self.config = config
        if client is None:
            import boto3  # optional dependency (requirements-cloud.txt)
            client = boto3.client("s3", region_name=config.region)
        self.client = client

    def remote_checksum(self, key: str) -> str | None:
        from botocore.exceptions import ClientError
        try:
            head = self.client.head_object(Bucket=self.config.bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return head.get("Metadata", {}).get("sha256")

    def upload_file(self, path: Path, key: str, dry_run: bool = False) -> str:
        local = sha256_file(path)
        if self.remote_checksum(key) == local:
            return "skipped_unchanged"
        if dry_run:
            return "would_upload"
        with path.open("rb") as fh:
            self.client.put_object(Bucket=self.config.bucket, Key=key, Body=fh, ServerSideEncryption="AES256",
                                   Metadata={"sha256": local})
        return "uploaded"

    def upload_dir(self, directory: Path, area: str, pattern: str = "*", dry_run: bool = False) -> dict[str, str]:
        results = {}
        for p in sorted(directory.rglob(pattern)):
            if p.is_file() and not p.name.startswith("."):
                rel = p.relative_to(directory).as_posix()
                results[rel] = self.upload_file(p, self.config.key(area, rel), dry_run=dry_run)
        log.info("s3 upload", extra={"area": area, "files": len(results),
                                     "uploaded": sum(v == "uploaded" for v in results.values())})
        return results

    def download_dir(self, area: str, dest: Path) -> list[Path]:
        prefix = self.config.key(area, "")
        out = []
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.config.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                target = dest / obj["Key"][len(prefix):]
                target.parent.mkdir(parents=True, exist_ok=True)
                self.client.download_file(self.config.bucket, obj["Key"], str(target))
                out.append(target)
        return out

    def verify(self, directory: Path, area: str) -> dict[str, bool]:
        return {p.relative_to(directory).as_posix(): self.remote_checksum(self.config.key(area, p.relative_to(directory).as_posix()))
                == sha256_file(p) for p in sorted(directory.rglob("*")) if p.is_file() and not p.name.startswith(".")}


def _area_dir(what: str) -> Path:
    s = get_settings()
    return {"raw": s.raw_dir, "processed": s.processed_dir}[what]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["upload", "download", "verify"])
    ap.add_argument("--what", choices=["raw", "processed"], default="processed")
    ap.add_argument("--dest", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = S3Config.from_env()
    if cfg is None:
        print("COMMERCEIQ_S3_BUCKET is not set - S3 integration disabled; local storage is used.")
        return 0
    s3 = S3Storage(cfg)
    if a.action == "upload":
        res = s3.upload_dir(_area_dir(a.what), a.what, dry_run=a.dry_run)
    elif a.action == "download":
        res = [str(p) for p in s3.download_dir(a.what, a.dest or _area_dir(a.what))]
    else:
        res = s3.verify(_area_dir(a.what), a.what)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
