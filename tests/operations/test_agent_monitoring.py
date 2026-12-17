from unittest.mock import Mock

import pytest
from langsmith.utils import tracing_is_enabled

from app.agents import monitoring as metrics


@pytest.fixture
def exporter(monkeypatch):
    config = metrics.MonitorSettings(_env_file=None, langsmith_monitoring=True,
                                     langsmith_api_key="synthetic-canary")
    client = Mock()
    monkeypatch.setattr(metrics, "_settings", lambda: config)
    monkeypatch.setattr(metrics, "_client", lambda: client)
    monkeypatch.setattr(metrics._pool, "submit", lambda fn, *args: fn(*args))
    return config, client.create_run


@pytest.mark.parametrize("name", sorted(metrics.WORKFLOWS))
def test_summary_only(exporter, name):
    _, send = exporter
    with metrics.monitor(name):
        assert tracing_is_enabled() is False
    run = send.call_args.kwargs
    assert run["name"] == f"ridedesk.{name}"
    assert run["inputs"] == run["outputs"] == {}
    assert run["end_time"] >= run["start_time"]
    assert run["error"] is None
    assert "canary" not in str(run)


def test_failure_is_sanitised_and_reraised(exporter, caplog):
    _, send = exporter
    send.side_effect = RuntimeError("export-canary")
    with pytest.raises(PermissionError, match="ticket-canary"):
        with metrics.monitor("support"):
            raise PermissionError("ticket-canary")
    assert send.call_args.kwargs["error"] == "workflow_failed"
    assert "canary" not in str(send.call_args) + caplog.text


def test_disabled_missing_key_and_unknown_names(exporter):
    config, send = exporter
    with metrics.monitor("ticket-canary"):
        pass
    config.langsmith_monitoring = False
    with metrics.monitor("support"):
        pass
    config.langsmith_monitoring = True
    config.langsmith_api_key = metrics.SecretStr("")
    with metrics.monitor("fraud"):
        pass
    send.assert_not_called()


def test_real_graph_with_nested_spans(exporter):
    import asyncio
    from contextlib import asynccontextmanager
    from app.agents import fraud

    @asynccontextmanager
    async def tools():
        yield None, dict(ticket_id="different", trip_id="trip", evidence_version="v1")

    _, send = exporter
    request = fraud.GPSRequest(ticket_id="ticket-canary", trip_id="trip", evidence_version="v1")
    with metrics.monitor("support"):
        assert asyncio.run(fraud.investigate(tools(), request)) is None
    runs = {call.kwargs["name"]: call.kwargs for call in send.call_args_list}
    root = runs["ridedesk.support"]
    child = runs["ridedesk.fraud"]
    assert child["parent_run_id"] == root["id"]
    for node in ("read_gps_signals", "assess_reliability"):
        step = runs["ridedesk." + node]
        assert step["parent_run_id"] == child["id"]
        assert step["trace_id"] == root["id"]
        assert step["dotted_order"].startswith(child["dotted_order"] + ".")
    assert "canary" not in str(runs)
