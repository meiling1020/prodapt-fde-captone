"""One 30-second operator cycle with a contact surge and one second of peak GPS."""
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from uuid import uuid4

import gevent
from gevent.event import Event
from locust import HttpUser, events, task
from locust.exception import StopUser

folder = Path(os.environ["WAVE_DIR"])
sessions = json.loads((folder / "sessions").read_text())
rider, batches = json.loads((folder / "points").read_text())
jobs = [(i * 30 / len(sessions), "chat", pair) for i, pair in enumerate(sessions)]
jobs += [(i / 7, "report", None) for i in range(210)]
jobs += [(i / len(batches), "gps", batch) for i, batch in enumerate(batches)]
total = len(jobs)
ready = Event()
results = defaultdict(list)
tickets = set()
dispatched = []


@events.test_stop.add_listener
def summary(environment, **kwargs):
    if sum(map(len, results.values())) != total or len(tickets) != 210:
        environment.process_exit_code = 2
    for name, rows in results.items():
        times = sorted(end - begin for begin, end in rows)
        print(name, "count, last dispatch, last finish, P50/P95/max seconds:", len(rows),
              max(a for a, b in rows), max(b for a, b in rows),
              *[times[ceil(len(times) * p) - 1] for p in (.5, .95, 1)])
    print("GPS points dispatched by 1s:", sum(dispatched))


class Request(HttpUser):
    @task
    def send(self):
        global start
        offset, name, data = jobs.pop()
        headers = {"X-Copilot-Request": "1"}
        if name == "gps":
            path = "/events"
            headers = {"Authorization": "Bearer " + os.environ["COPILOT_INGEST_TOKEN"]}
            body = {"version": "v4", "source": "points", "records": data}
        elif name == "chat":
            path = "/chat"
            headers["Cookie"] = "__Host-copilot=" + data[1]
            body = {"ticket_id": data[0], "question": "How much can I refund?"}
        else:
            path = "/reports"
            headers.update({"Cookie": "__Host-copilot=" + rider, "Idempotency-Key": str(uuid4())})
            body = {"type": "payment", "description": "Please check the recorded payment.",
                    "reported_at": datetime.now(timezone.utc).isoformat()}
        if not jobs:
            start = time.monotonic()
            (folder / "start").write_text(str(time.time()))
            ready.set()
        ready.wait()
        gevent.sleep(max(0, start + offset - time.monotonic()))
        begin = time.monotonic() - start
        if name == "gps" and begin <= 1:
            dispatched.append(len(data))
        with self.client.post(path, json=body, headers=headers, verify=str(folder / "cert"),
                              timeout=60, catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")
            else:
                value = response.json()
                if name == "gps" and value != dict(accepted=len(data), rejected=0, duplicate=0):
                    response.failure("GPS counts")
                if name == "chat" and (not value.get("chat_answer") or value.get("amount") != "100.00"
                                       or value.get("generation_mode") != "rules_only"):
                    response.failure("Chat mismatch")
                if name == "report":
                    tickets.add(value["ticket_id"])
        results[name].append((begin, time.monotonic() - start))
        if sum(map(len, results.values())) == total:
            gevent.spawn(self.environment.runner.quit)
        raise StopUser()
