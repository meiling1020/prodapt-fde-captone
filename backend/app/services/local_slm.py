"""Manage the optional Day 22 model alongside the demo API."""

import asyncio
import logging
import os
import socket
from contextlib import suppress

from ..settings import CAPSTONE_DIR, settings

LOG = logging.getLogger("uvicorn.error")


async def serve_local_slm():
    """Load Qwen in the background so Safety intake can start immediately."""
    if settings.local_slm_model != "qwen2.5:1.5b":
        return
    with socket.socket() as probe:
        probe.settimeout(0.1)
        if probe.connect_ex(("127.0.0.1", 8767)) == 0:
            LOG.info("Local model port already in use. Skipping Qwen startup.")
            return

    python = CAPSTONE_DIR.parent / ".venv/bin/python"
    script = CAPSTONE_DIR / "scripts/operations/serve_training_slm.py"
    env = {key: os.environ[key] for key in ("HOME", "PATH", "TMPDIR", "LANG") if key in os.environ}
    env["HF_HUB_OFFLINE"] = "1"
    # Optional compatibility packages for the shared training environment.
    deps = CAPSTONE_DIR / ".runtime/qwen-deps"
    if deps.is_dir():
        env["PYTHONPATH"] = str(deps)
    LOG.info("Starting offline Qwen. Local drafts require warm-up.")
    try:
        child = await asyncio.create_subprocess_exec(str(python), str(script), env=env)
    except OSError:
        LOG.warning("Unable to start Qwen. Check the repository training environment.")
        return
    try:
        code = await child.wait()
        LOG.warning("Local Qwen exited (%s). Check the Day 22 checkpoint and dependencies.", code)
    finally:
        if child.returncode is None:
            with suppress(ProcessLookupError):
                child.terminate()
            try:
                await asyncio.wait_for(child.wait(), 5)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    child.kill()
                await child.wait()
