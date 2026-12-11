"""Receiver of Grafana alert notifications."""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from abt_api.container import Services, services
from abt_library.services.notices import publish_notice

router = APIRouter(prefix="/api")
ServicesDep = Annotated[Services, Depends(services)]

_BEARER = "Bearer "
_FIRING = "firing"
_FIRING_LEVEL = "error"
_RESOLVED_LEVEL = "success"
_UNAUTHORIZED = 401


class GrafanaAlert(BaseModel):
    """One alert of a Grafana webhook notification."""

    status: str
    labels: dict[str, str] = {}
    annotations: dict[str, str] = {}
    startsAt: str = ""
    fingerprint: str = ""


class GrafanaNotification(BaseModel):
    """Body of a Grafana webhook notification."""

    alerts: list[GrafanaAlert]


def _notice(alert: GrafanaAlert) -> dict[str, Any]:
    """Return the web notification of an alert."""
    title = alert.annotations.get("summary") or alert.labels.get("alertname", "")
    detail = alert.annotations.get("description", "")
    firing = alert.status == _FIRING
    prefix = "Cảnh báo" if firing else "Hết cảnh báo"
    text = f"{prefix}: {title}" + (f". {detail}" if firing and detail else "")
    return {
        "event_id": f"alert-{alert.fingerprint}-{alert.status}-{alert.startsAt}",
        "book_id": "",
        "level": _FIRING_LEVEL if firing else _RESOLVED_LEVEL,
        "text": text,
        "occurred_at": alert.startsAt,
    }


@router.post("/alerts", status_code=204)
async def receive_alerts(
    app: ServicesDep,
    notification: GrafanaNotification,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Publish each alert of a Grafana notification as a web notification.

    Raises:
        HTTPException: 401 when the bearer token is missing or does not match
            ``kafka.notifier.alerts_token``, or when that token is empty.
    """
    settings = app.settings.kafka.notifier
    expected = settings.alerts_token
    supplied = (authorization or "").removeprefix(_BEARER)
    if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=_UNAUTHORIZED, detail="Invalid alert token")
    for alert in notification.alerts:
        await run_in_threadpool(publish_notice, app.infra.redis, settings, _notice(alert))
