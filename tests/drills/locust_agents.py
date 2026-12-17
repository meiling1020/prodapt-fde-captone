"""One synchronized chat per Support user, launched by agent_wave.py."""
import json
import os
import time

import gevent
from gevent.event import Event
from locust import HttpUser, events, task
from locust.exception import StopUser

folder = os.environ["WAVE_DIR"]
with open(folder + "/sessions") as stream:
    sessions = json.load(stream)
total = len(sessions)
ready = Event()
completed = 0
latencies = []


@events.test_stop.add_listener
def summary(environment, **kwargs):
    if completed != total:
        environment.process_exit_code = 2
    if latencies:
        print("Completed, wall seconds, P50/P95/max seconds:", completed,
              time.monotonic() - started, *[sorted(latencies)[int(p * completed)-1] for p in (.5, .95, 1)])


class Support(HttpUser):
    @task
    def chat(self):
        global completed, started
        ticket, token = sessions.pop()
        if not sessions:
            started = time.monotonic()
            ready.set()
        ready.wait()
        before = time.monotonic()
        with self.client.post("/chat", json={"ticket_id": ticket, "question": "How much can I refund?"},
                              cookies={"__Host-copilot": token}, headers={"X-Copilot-Request": "1"},
                              verify=folder + "/cert", timeout=75, catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")
            else:
                body = response.json()
                if not body.get("chat_answer") or body.get("amount") != "100.00" or body.get("generation_mode") != "rules_only":
                    response.failure("Unexpected chat result")
        latencies.append(time.monotonic() - before)
        completed += 1
        if completed == total:
            gevent.spawn(self.environment.runner.quit)
        raise StopUser()
