"""Best-effort workflow metrics. Never pass graph state or exceptions to the exporter."""

import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from contextvars import ContextVar
from functools import lru_cache, wraps
from inspect import iscoroutinefunction
from threading import BoundedSemaphore
from uuid import uuid4

from langsmith import Client, tracing_context
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..settings import CAPSTONE_DIR

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent-monitor")
_slots = BoundedSemaphore(64)
WORKFLOWS = {"support", "fraud", "compliance", "safety.screen", "safety.review"}


NODES = {
    "read_support_evidence",
    "investigate_gps",
    "read_gps_signals",
    "assess_reliability",
    "screen_signals",
    "read_review_guidance",
    "compare_licences",
    "verify_review_binding",
}
_current = ContextVar("agent_span", default=None)


class MonitorSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=CAPSTONE_DIR / ".env", extra="ignore",
                                      hide_input_in_errors=True)

    langsmith_monitoring: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_endpoint: str = "https://apac.api.smith.langchain.com"
    langsmith_workspace_id: str = ""
    langsmith_project: str = "ridedesk-agents"


@lru_cache
def _settings():
    return MonitorSettings()


@lru_cache
def _client():
    config = _settings()
    endpoint = config.langsmith_endpoint.rstrip("/")
    if endpoint not in {"https://api.smith.langchain.com", "https://eu.api.smith.langchain.com",
                        "https://apac.api.smith.langchain.com"}:
        raise ValueError("Unsupported monitoring endpoint")
    return Client(api_url=endpoint, api_key=config.langsmith_api_key.get_secret_value(),
                  workspace_id=config.langsmith_workspace_id or None, timeout_ms=2000,
                  auto_batch_tracing=False, omit_traced_runtime_info=True)


def _export(name, start, end, failed, span, parent):
    try:
        _client().create_run(name=f"ridedesk.{name}", run_type="chain", id=span[0],
                             trace_id=span[1], dotted_order=span[2],
                             parent_run_id=parent[0] if parent else None,
                             extra={"metadata": {"component": "node" if name in NODES else "workflow"}},
                             project_name=_settings().langsmith_project, inputs={}, outputs={},
                             start_time=start, end_time=end, error="workflow_failed" if failed else None,
                             tags=["langgraph", name])
    except Exception:
        logger.warning("LangSmith summary export failed")
    finally:
        _slots.release()


def _record(name, start, failed, span, parent):
    try:
        config = _settings()
        if not config.langsmith_monitoring:
            return
        if not config.langsmith_api_key.get_secret_value():
            logger.warning("LangSmith monitoring requires an API key")
            return
        if not _slots.acquire(blocking=False):
            logger.warning("LangSmith summary queue full")
            return
        try:
            _pool.submit(_export, name, start, datetime.now(timezone.utc), failed, span, parent)
        except Exception:
            _slots.release()
            raise
    except Exception:
        logger.warning("LangSmith monitoring unavailable")


@contextmanager
def monitor(name):
    with tracing_context(enabled=False):
        parent = _current.get()
        if name not in WORKFLOWS and (name not in NODES or parent is None):
            yield
            return
        start = datetime.now(timezone.utc)
        run_id = uuid4()
        order = start.strftime("%Y%m%dT%H%M%S%fZ") + str(run_id)
        span = (run_id, parent[1] if parent else run_id,
                f"{parent[2]}.{order}" if parent else order)
        token = _current.set(span)
        failed = True
        try:
            yield
            failed = False
        finally:
            _current.reset(token)
            _record(name, start, failed, span, parent)


def monitored_node(fn):
    """Time a named graph step without inspecting its arguments or result."""
    if iscoroutinefunction(fn):
        @wraps(fn)
        async def invoke(*args, **kwargs):
            with monitor(fn.__name__):
                return await fn(*args, **kwargs)
    else:
        @wraps(fn)
        def invoke(*args, **kwargs):
            with monitor(fn.__name__):
                return fn(*args, **kwargs)
    return invoke
