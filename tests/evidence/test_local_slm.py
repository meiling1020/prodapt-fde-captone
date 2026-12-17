"""Exercise the demo model lifecycle without opening ports or loading weights."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services import local_slm

pytestmark = pytest.mark.anyio


@pytest.fixture
def launcher(monkeypatch):
    monkeypatch.setattr(local_slm.settings, "local_slm_model", "qwen2.5:1.5b")
    network = MagicMock()
    monkeypatch.setattr(local_slm, "socket", network)
    probe = network.socket.return_value.__enter__.return_value
    probe.connect_ex.return_value = 1
    spawn = AsyncMock()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    return probe, spawn


async def test_skip_existing_or_disabled_model(launcher, monkeypatch):
    probe, spawn = launcher
    probe.connect_ex.return_value = 0
    await local_slm.serve_local_slm()
    probe.connect_ex.assert_called_once_with(("127.0.0.1", 8767))
    monkeypatch.setattr(local_slm.settings, "local_slm_model", "")
    await local_slm.serve_local_slm()
    assert probe.connect_ex.call_count == 1
    spawn.assert_not_called()


async def test_missing_training_environment_is_optional(launcher, caplog):
    _, spawn = launcher
    spawn.side_effect = FileNotFoundError()
    await local_slm.serve_local_slm()
    assert "Unable to start Qwen" in caplog.text


async def test_owned_model_stops_with_api(launcher):
    _, spawn = launcher
    child = MagicMock(returncode=None)
    stopped = asyncio.Event()
    child.wait = stopped.wait
    child.terminate.side_effect = stopped.set
    spawn.return_value = child
    task = asyncio.create_task(local_slm.serve_local_slm())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    child.terminate.assert_called_once()
    child.kill.assert_not_called()
    env = spawn.call_args.kwargs["env"]
    assert env["HF_HUB_OFFLINE"] == "1" and "OPENAI_API_KEY" not in env
