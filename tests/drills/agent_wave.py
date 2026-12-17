"""Opt-in loopback Locust drill. Run explicitly via pytest."""
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import uvicorn
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import LoginSession, SourceEvent
from app.security.access import digest
from app.services.evidence import search
from tests.drills import load


@pytest.mark.parametrize("mixed", [False, True], ids=["burst", "production"])
def test_agent_wave(seed_database, monkeypatch, mixed):
    if mixed:
        monkeypatch.setenv("COPILOT_INGEST_TOKEN", secrets.token_urlsafe(32))
        monkeypatch.setattr(load, "GPS_TRIPS", 331)
    count = 1000
    monkeypatch.setattr(load, "USERS", count)
    monkeypatch.setattr(search, "model_ready", lambda: False)
    with TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = f"https://127.0.0.1:{sock.getsockname()[1]}"
        key, cert = folder + "/key", folder + "/cert"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-keyout", key, "-out", cert], check=True, stderr=subprocess.DEVNULL)
        app = create_app(Path(folder) / "load.sqlite3")
        server = uvicorn.Server(uvicorn.Config(app, ssl_keyfile=key, ssl_certfile=cert,
                                               access_log=False, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            engine = app.state.engine
            operators, _, _, trips = load.seed_load(engine, seed_database)
            sessions = []
            with Session(engine) as db, db.begin():
                for operator, ticket in operators:
                    token = secrets.token_urlsafe()
                    db.add(LoginSession(token_hash=digest(token), account_id=operator,
                                        expires_at=int(time.time()) + 300))
                    sessions.append((ticket, token))
                if mixed:
                    rider = secrets.token_urlsafe()
                    db.add(LoginSession(token_hash=digest(rider), account_id="R-101",
                                        expires_at=int(time.time()) + 300))
            if mixed:
                with open(folder + "/points", "w") as stream:
                    json.dump([rider, [load.point_batch(trip) for trip in trips[:-1]] + [load.point_batch(trips[-1])[-19:]]], stream)
            with open(folder + "/sessions", "w") as stream:
                json.dump(sessions, stream)
            workload = "production" if mixed else "agents"
            result = subprocess.run(["uvx", "--offline", "locust", "-f", f"tests/drills/locust_{workload}.py",
                            "--headless", "--host", host, "--users", str(count + 542 if mixed else count), "--spawn-rate", "100",
                            "--run-time", "100s", "--only-summary", "--csv", folder + "/wave"],
                           env={**os.environ, "WAVE_DIR": folder}, timeout=120)
            if mixed:
                start = float(Path(folder, "start").read_text())
                with Session(engine) as db:
                    rows = db.query(SourceEvent.processed_at).filter(
                        SourceEvent.source == "points", SourceEvent.trip_id.like("T-LOAD-%")).all()
                times = [datetime.fromisoformat(t).timestamp() - start for t, in rows if t]
                print("GPS stored, published, within 1s, last seconds:",
                      len(rows), len(times), sum(0 <= t <= 1 for t in times), max(times, default=None))
                assert len(rows) == len(times) == 50000
            result.check_returncode()
        finally:
            server.should_exit = True
            thread.join(timeout=15)
