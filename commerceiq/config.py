"""Central configuration. All settings come from environment variables (optionally a .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _path(env: str, default: str) -> Path:
    p = Path(os.getenv(env, default))
    return p if p.is_absolute() else PROJECT_ROOT / p


@dataclass(frozen=True)
class Settings:
    raw_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_RAW_DIR", "data/raw/olist"))
    processed_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_PROCESSED_DIR", "data/processed"))
    quarantine_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_QUARANTINE_DIR", "data/quarantine"))
    exports_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_EXPORTS_DIR", "data/exports"))
    demo_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_DEMO_DIR", "data/demo"))
    reports_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_REPORTS_DIR", "reports"))
    artifacts_dir: Path = field(default_factory=lambda: _path("COMMERCEIQ_ARTIFACTS_DIR", "ml/artifacts"))
    data_backend: str = field(default_factory=lambda: os.getenv("COMMERCEIQ_DATA_BACKEND", "postgres"))

    @property
    def warehouse_url(self) -> str:
        url = os.getenv("WAREHOUSE_URL")
        if url:
            return url
        user = os.getenv("WAREHOUSE_USER", "commerceiq")
        pwd = os.getenv("WAREHOUSE_PASSWORD", "commerceiq_local_dev")
        host = os.getenv("WAREHOUSE_HOST", "localhost")
        port = os.getenv("WAREHOUSE_PORT", "5433")
        db = os.getenv("WAREHOUSE_DB", "commerceiq")
        return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"

    @property
    def figures_dir(self) -> Path:
        return self.reports_dir / "figures"

    @property
    def analytics_out_dir(self) -> Path:
        return self.exports_dir / "analytics"


def get_settings() -> Settings:
    return Settings()
