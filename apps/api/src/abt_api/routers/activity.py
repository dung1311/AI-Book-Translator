"""Activity endpoints: job notifications and model usage."""

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated, Any, cast

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from abt_api.container import Services, services
from abt_api.schemas import OutboxStatus, UsageOut, UsageRow
from abt_library.services.documents import now
from abt_library.services.notices import NOTICE_FIELD
from abt_storage.models import OutboxEvent, UsageDaily

router = APIRouter(prefix="/api")
ServicesDep = Annotated[Services, Depends(services)]

_NEW_ENTRIES = "$"
_MAX_USAGE_DAYS = 366


@router.get("/notifications")
async def notifications(
    app: ServicesDep,
    request: Request,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Stream job notifications written by the notifier consumer as server-sent events.

    Only notifications written after the connection are sent; a reconnecting client
    resumes after ``Last-Event-ID``.
    """
    events = app.settings.events
    stream_name = app.settings.kafka.notifier.stream
    client = aioredis.Redis.from_url(
        app.settings.infrastructure.redis_url,
        decode_responses=True,
        socket_timeout=events.read_timeout_s,
    )

    async def stream() -> AsyncIterator[str]:
        cursor = last_event_id or _NEW_ENTRIES
        try:
            yield ": connected\n\n"
            while not await request.is_disconnected():
                reply = cast(
                    "list[Any] | None",
                    await client.xread({stream_name: cursor}, block=events.block_ms),
                )
                entries = [entry for _name, items in reply or [] for entry in items]
                if not entries:
                    yield ": keepalive\n\n"
                    continue
                for entry_id, fields in entries:
                    cursor = str(entry_id)
                    yield f"id: {cursor}\nevent: notice\ndata: {fields[NOTICE_FIELD]}\n\n"
        finally:
            await client.aclose()

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


def _usage(app: Services, days: int) -> UsageOut:
    """Read the usage rows of the last days and the outbox backlog."""
    stamp = now()
    first_day = (stamp - timedelta(days=days - 1)).date()
    with app.infra.sessions() as session:
        rows = session.scalars(
            select(UsageDaily)
            .where(UsageDaily.day >= first_day)
            .order_by(UsageDaily.day.desc(), UsageDaily.profile, UsageDaily.model)
        ).all()
        pending, oldest = session.execute(
            select(func.count(), func.min(OutboxEvent.created_at)).where(
                OutboxEvent.published_at.is_(None)
            )
        ).one()
    return UsageOut(
        days=days,
        rows=[
            UsageRow(
                day=row.day.isoformat(),
                profile=row.profile,
                model=row.model,
                requests=row.requests,
                tokens_in=row.tokens_in,
                tokens_out=row.tokens_out,
                cost_usd=row.cost_usd,
            )
            for row in rows
        ],
        outbox=OutboxStatus(
            pending=pending,
            oldest_age_s=(stamp - oldest).total_seconds() if oldest is not None else None,
        ),
    )


@router.get("/usage")
async def usage(
    app: ServicesDep, days: Annotated[int, Query(ge=1, le=_MAX_USAGE_DAYS)] = 30
) -> UsageOut:
    """Return model usage per day, profile and model, and the outbox backlog."""
    return await run_in_threadpool(_usage, app, days)
