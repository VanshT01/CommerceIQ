"""Headless Streamlit smoke tests (streamlit.testing.AppTest).

* With an empty demo directory the app must show a clear "backend unavailable" message, not crash.
* When the demo dataset exists (after `make demo-data`) every page must render without exceptions.
"""
import os
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from commerceiq.config import PROJECT_ROOT  # noqa: E402

APP = str(PROJECT_ROOT / "dashboard" / "app.py")
PAGES = sorted(p.name for p in (PROJECT_ROOT / "dashboard" / "views").glob("*.py"))
DEMO_DIR = Path(os.getenv("COMMERCEIQ_DEMO_DIR", PROJECT_ROOT / "data" / "demo"))
HAS_DEMO = (DEMO_DIR / "mart_executive_kpis.parquet").exists()


def _fresh_service(monkeypatch, demo_dir):
    from dashboard.services import data_service
    monkeypatch.setenv("COMMERCEIQ_DATA_BACKEND", "demo")
    monkeypatch.setenv("COMMERCEIQ_DEMO_DIR", str(demo_dir))
    data_service.get_service.cache_clear()


def test_app_shows_message_when_data_missing(monkeypatch, tmp_path):
    _fresh_service(monkeypatch, tmp_path)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("unavailable" in e.value for e in at.error)


@pytest.mark.skipif(not HAS_DEMO, reason="demo dataset not built (run `make demo-data`)")
@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_on_demo_data(monkeypatch, page):
    _fresh_service(monkeypatch, DEMO_DIR)
    at = AppTest.from_file(APP, default_timeout=180).run()
    at.switch_page(f"views/{page}").run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title, "page rendered no title"
