"""Local ride-hailing copilot API."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .agents.safety import worker as safety_worker
from .database import open_database
from .routers import auth, drivers
from .routers.operations import audit, incidents, policies
from .routers.reviews import compliance, sensitive_actions, unmask
from .routers.tickets import intake_reports, safety, ticket_replies, ticket_workbench
from .services.operations.ingest import drain


def create_app(database_path: Path | None = None) -> FastAPI:
    """Build the API with a configurable database path so tests can use temporary files."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Open the database at startup and release its connections at shutdown."""
        app.state.engine = open_database(database_path)
        screening = None
        stop_screening = asyncio.Event()
        try:
            # Resume committed evidence after an interrupted local import.
            drain(app.state.engine)
            screening = asyncio.create_task(safety_worker(app.state.engine, stop_screening))
            yield
        finally:
            # A threadpool database operation can outlive cancellation of its caller.
            stop_screening.set()
            try:
                if screening is not None:
                    await screening
            finally:
                app.state.engine.dispose()

    api = FastAPI(title="Ride-hailing copilot", lifespan=lifespan)

    @api.middleware("http")
    async def protect_session(request: Request, call_next):
        request.state.ingress = monotonic()
        protected = ("/auth/", "/tickets", "/chat", "/reports", "/safety", "/events",
                     "/incidents", "/compliance", "/actions", "/review", "/driver/", "/audit", "/policies")
        if request.url.path.startswith(protected) and request.url.scheme != "https":
            return JSONResponse({"detail": "HTTPS required"}, status_code=403,
                                headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        # Ask browsers and proxies to avoid storing private responses after sign-out.
        response.headers["Cache-Control"] = "no-store"
        return response

    @api.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        """Keep submitted values such as passwords out of validation errors."""
        if audit_event := sensitive_actions.attempt_event(request):
            await run_in_threadpool(sensitive_actions.audit_invalid_body, request, audit_event)
        return JSONResponse({"detail": "Invalid input"}, status_code=422)

    @api.get("/health")
    def health() -> dict[str, str]:
        """Report process liveness without inspecting credentials or external services."""
        return {"status": "ok"}

    api.include_router(incidents.router)
    api.include_router(policies.router)
    api.include_router(auth.router)
    api.include_router(drivers.router)
    api.include_router(ticket_workbench.router)
    api.include_router(intake_reports.router)
    api.include_router(ticket_replies.router)
    api.include_router(safety.router)
    api.include_router(unmask.router)
    api.include_router(compliance.router)
    api.include_router(sensitive_actions.router)
    api.include_router(audit.router)
    return api


app = create_app()
