"""Idempotency and transactional rollback of the raw-layer upsert, on a throwaway table in `raw`."""
import uuid

import pandas as pd
import pytest
from sqlalchemy import text

from ingestion.load_postgres import upsert_frame
from ingestion.schemas import SourceSpec

pytestmark = pytest.mark.integration


@pytest.fixture
def spec(engine):
    s = SourceSpec(name=f"pytest_{uuid.uuid4().hex[:8]}", filename="synthetic.csv",
                   columns={"k": "string", "v": "float"}, primary_key=("k",))
    yield s
    with engine.begin() as c:
        c.execute(text(f"drop table if exists raw.{s.table}"))


def frame(rows):
    df = pd.DataFrame(rows, columns=["k", "v"])
    df.insert(0, "_source_row_number", range(1, len(df) + 1))
    return df


def count(engine, spec):
    with engine.connect() as c:
        return c.execute(text(f"select count(*) from raw.{spec.table}")).scalar()


def test_upsert_is_idempotent_and_syncs_changes(engine, spec):
    df = frame([("a", 1.0), ("b", 2.0), ("c", 3.0)])
    assert upsert_frame(engine, spec, df, checksum="x", run_id="t1") == (3, 0, 0)
    assert upsert_frame(engine, spec, df, checksum="x", run_id="t2") == (0, 0, 0)  # rerun: no changes
    changed = frame([("a", 1.0), ("b", 20.0), ("d", 4.0)])
    assert upsert_frame(engine, spec, changed, checksum="y", run_id="t3") == (1, 1, 1)
    with engine.connect() as c:
        rows = dict(c.execute(text(f"select k, v from raw.{spec.table}")).all())
    assert rows == {"a": 1.0, "b": 20.0, "d": 4.0}


def test_failure_mid_load_rolls_back_everything(engine, spec):
    upsert_frame(engine, spec, frame([("a", 1.0)]), checksum="x", run_id="t1")

    def boom():
        raise RuntimeError("simulated crash after COPY")

    with pytest.raises(RuntimeError):
        upsert_frame(engine, spec, frame([("z", 9.0), ("y", 8.0)]), checksum="y", run_id="t2", fail_after_copy=boom)
    assert count(engine, spec) == 1
