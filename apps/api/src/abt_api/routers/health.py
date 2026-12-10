"""Liveness and readiness endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy import text

from abt_api.container import Services, services

router = APIRouter(prefix="/api")
ServicesDep = Annotated[Services, Depends(services)]

_OK = "ok"
_UNAVAILABLE = 503


@router.get("/health")
async def health() -> dict[str, str]:
    """Return ``ok`` while the process serves requests."""
    return {"status": _OK}


@router.get("/ready")
async def ready(app: ServicesDep) -> JSONResponse:
    """Check Postgres, Redis and Temporal.

    Returns:
        ``200`` with ``ok`` per dependency, or ``503`` with the error of each failed one.
    """
    checks: dict[str, str] = {}

    def check_database() -> None:
        with app.infra.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    for name, probe in (("postgres", check_database), ("redis", app.infra.redis.ping)):
        try:
            await run_in_threadpool(probe)
            checks[name] = _OK
        except Exception as exc:
            checks[name] = str(exc) or type(exc).__name__
    try:
        await app.jobs.client.service_client.check_health()
        checks["temporal"] = _OK
    except Exception as exc:
        checks["temporal"] = str(exc) or type(exc).__name__
    healthy = all(value == _OK for value in checks.values())
    return JSONResponse(status_code=200 if healthy else _UNAVAILABLE, content=checks)
