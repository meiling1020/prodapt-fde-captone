"""Synthetic platform alerts API for a loopback incident demo."""

from functools import lru_cache

from fastapi import FastAPI

from scripts.demo.seed_incidents import examples

app = FastAPI()


@lru_cache(maxsize=1)
def sample_alerts():
    return examples()["alerts"]


@app.get("/platform/alerts")
def platform_alerts():
    return {"alerts": sample_alerts()}
