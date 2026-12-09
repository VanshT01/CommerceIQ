from orchestration.dags.pipeline_steps import STEPS


def test_steps_are_unique_and_ordered():
    ids = [s.task_id for s in STEPS]
    assert len(ids) == len(set(ids))
    assert ids.index("load_postgres_raw") < ids.index("dbt_transform") < ids.index("dbt_test") < ids.index("refresh_analytics")
    assert ids[-1] == "publish_reports_and_extracts"


def test_steps_use_configurable_interpreters_and_timeouts():
    for s in STEPS:
        assert s.timeout_minutes > 0 and s.description
        assert "python " not in s.command  # always "$CQ_PY", never a bare interpreter
