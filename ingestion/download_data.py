"""Acquire the Olist Brazilian E-commerce dataset reproducibly.

Strategy (first that succeeds wins):
1. ``OLIST_SOURCE_DIR`` / ``--source-dir``: a directory that already contains the CSVs
   (manual download fallback: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).
2. KaggleHub ``dataset_download('olistbr/brazilian-ecommerce')``. Public datasets download
   anonymously; set KAGGLE_USERNAME/KAGGLE_KEY if Kaggle requires authentication.

Files are copied (never modified) into ``data/raw/olist`` and a manifest with SHA-256 checksums,
sizes and provenance is written next to them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from commerceiq.config import get_settings
from commerceiq.logging import get_logger
from ingestion.schemas import SOURCES

log = get_logger("ingestion.download")

KAGGLE_HANDLE = "olistbr/brazilian-ecommerce"
DATASET_URL = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
LICENSE = "CC BY-NC-SA 4.0 (as listed on the Kaggle dataset page)"
ATTRIBUTION = "Olist Store / Brazilian E-Commerce Public Dataset by Olist, published on Kaggle"


class DataAcquisitionError(RuntimeError):
    """Raised when the dataset cannot be located or downloaded."""


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def expected_filenames() -> list[str]:
    return sorted(spec.filename for spec in SOURCES.values())


def missing_files(directory: Path) -> list[str]:
    return [f for f in expected_filenames() if not (directory / f).is_file()]


def _download_with_kagglehub() -> Path:
    try:
        import kagglehub
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise DataAcquisitionError("kagglehub is not installed") from exc
    log.info("downloading dataset via kagglehub", extra={"handle": KAGGLE_HANDLE})
    try:
        return Path(kagglehub.dataset_download(KAGGLE_HANDLE))
    except Exception as exc:
        raise DataAcquisitionError(
            f"KaggleHub download failed ({exc}). Download the archive manually from {DATASET_URL}, "
            "unzip it and rerun with --source-dir <folder> or OLIST_SOURCE_DIR=<folder>."
        ) from exc


def acquire(source_dir: Path | None = None, dest_dir: Path | None = None, force: bool = False) -> Path:
    settings = get_settings()
    dest = dest_dir or settings.raw_dir
    dest.mkdir(parents=True, exist_ok=True)

    if not force and not missing_files(dest) and (dest / "_manifest.json").exists():
        log.info("raw dataset already present; skipping acquisition", extra={"dir": str(dest)})
        return dest

    src = source_dir or (Path(os.environ["OLIST_SOURCE_DIR"]) if os.getenv("OLIST_SOURCE_DIR") else None)
    method = "local_directory"
    if src is None:
        src = _download_with_kagglehub()
        method = "kagglehub"

    absent = missing_files(src)
    if absent:
        raise DataAcquisitionError(f"Source directory {src} is missing expected files: {absent}")

    files = []
    for name in expected_filenames():
        target = dest / name
        shutil.copy2(src / name, target)
        files.append({"filename": name, "bytes": target.stat().st_size, "sha256": sha256_file(target)})

    manifest = {
        "dataset": KAGGLE_HANDLE,
        "url": DATASET_URL,
        "license": LICENSE,
        "attribution": ATTRIBUTION,
        "acquisition_method": method,
        "acquired_at": datetime.now(UTC).isoformat(),
        "files": files,
    }
    (dest / "_manifest.json").write_text(json.dumps(manifest, indent=2))
    log.info("dataset acquired", extra={"dir": str(dest), "method": method, "files": len(files)})
    return dest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-dir", type=Path, help="Directory with already-downloaded CSVs")
    parser.add_argument("--dest-dir", type=Path, help="Override destination (default data/raw/olist)")
    parser.add_argument("--force", action="store_true", help="Re-copy even if files are present")
    args = parser.parse_args(argv)
    acquire(args.source_dir, args.dest_dir, args.force)


if __name__ == "__main__":
    main()
