"""Shared fixtures. Unit tests use small SYNTHETIC frames only (never the real dataset); integration
tests need the local PostgreSQL warehouse and are skipped automatically when it is unreachable."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("LOG_FORMAT", "text")


def _warehouse_available() -> bool:
    try:
        from sqlalchemy import text

        from commerceiq.db import get_engine
        with get_engine().connect() as c:
            c.execute(text("select 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture(scope="session")
def engine():
    if not _warehouse_available():
        pytest.skip("PostgreSQL warehouse not reachable (start it with `make db-up`)")
    from commerceiq.db import get_engine
    return get_engine()
