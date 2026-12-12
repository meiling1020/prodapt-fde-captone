"""Local ride-hailing copilot API."""

from fastapi import FastAPI

app = FastAPI(title="Ride-hailing copilot")


@app.get("/health")
def health() -> dict[str, str]:
    """Report process liveness without inspecting credentials or external services."""
    return {"status": "ok"}
