"""System page endpoints: service web UIs and object storage usage."""

import asyncio
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from abt_api.container import Services, services
from abt_api.schemas import (
    DashboardOut,
    StorageFileOut,
    StorageGroupOut,
    StorageOut,
    SystemLinkOut,
    SystemLinksOut,
)
from abt_library import keys
from abt_library.errors import NotFoundError
from abt_storage.blobs import ObjectNotFoundError, StoredObject
from abt_storage.models import Book

router = APIRouter(prefix="/api/system")
ServicesDep = Annotated[Services, Depends(services)]

_BOOKS_PREFIX = "books/"
_UPLOADS_GROUP = "uploads"
_OTHER_GROUP = "other"
_SERVER_ERROR = 500


async def _reachable(client: httpx.AsyncClient, url: str) -> bool:
    """Return whether a URL answers with a status below 500."""
    try:
        response = await client.get(url)
    except httpx.HTTPError:
        return False
    return response.status_code < _SERVER_ERROR


@router.get("/links")
async def links(app: ServicesDep) -> SystemLinksOut:
    """Return the web UIs of backing services, each with whether it is up, and the
    Grafana dashboards to embed."""
    system = app.settings.system
    async with httpx.AsyncClient(timeout=system.probe_timeout_s) as client:
        states = await asyncio.gather(
            *(_reachable(client, link.probe_url) for link in system.links)
        )
    grafana = next(
        index for index, link in enumerate(system.links) if link.key == system.grafana_link
    )
    return SystemLinksOut(
        links=[
            SystemLinkOut(
                key=link.key,
                label=link.label,
                description=link.description,
                url=link.url,
                up=up,
            )
            for link, up in zip(system.links, states, strict=True)
        ],
        grafana_url=system.links[grafana].url.rstrip("/"),
        grafana_up=states[grafana],
        dashboards=[DashboardOut(uid=item.uid, label=item.label) for item in system.dashboards],
        dashboard_query=system.dashboard_query,
    )


def _group(key: str) -> str:
    """Return the storage group of a key: a book id, ``uploads`` or ``other``."""
    parts = PurePosixPath(key).parts
    if key.startswith(_BOOKS_PREFIX) and len(parts) > 2:
        return parts[1]
    if parts and parts[0] == _UPLOADS_GROUP:
        return _UPLOADS_GROUP
    return _OTHER_GROUP


def _prefix(group: str) -> str | None:
    """Return the key prefix listing a group's objects, or ``None`` for ``other``."""
    if group == _OTHER_GROUP:
        return None
    if group == _UPLOADS_GROUP:
        return f"{_UPLOADS_GROUP}/"
    return keys.book_prefix(group)


@router.get("/storage")
async def storage(app: ServicesDep) -> StorageOut:
    """Return the objects and bytes stored per book, for pending uploads and others."""
    objects: list[StoredObject] = await run_in_threadpool(app.infra.store.list, "")
    sizes: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for item in objects:
        totals = sizes[_group(item.key)]
        totals[0] += 1
        totals[1] += item.size
    with app.infra.sessions() as session:
        titles = dict(session.execute(select(Book.id, Book.title)).tuples().all())
    groups = [
        StorageGroupOut(
            key=group,
            title=titles.get(group),
            prefix=_prefix(group),
            objects=count,
            bytes=size,
        )
        for group, (count, size) in sorted(sizes.items(), key=lambda item: -item[1][1])
    ]
    return StorageOut(
        objects=sum(group.objects for group in groups),
        bytes=sum(group.bytes for group in groups),
        groups=groups,
    )


@router.get("/storage/files")
async def storage_files(
    app: ServicesDep, prefix: Annotated[str, Query(min_length=1)]
) -> list[StorageFileOut]:
    """Return the objects whose key starts with a prefix."""
    objects: list[StoredObject] = await run_in_threadpool(app.infra.store.list, prefix)
    return [
        StorageFileOut(key=item.key, bytes=item.size, modified=item.modified) for item in objects
    ]


@router.get("/storage/object")
async def storage_object(
    app: ServicesDep, key: Annotated[str, Query(min_length=1)]
) -> StreamingResponse:
    """Download one object.

    Raises:
        NotFoundError: If the key does not exist.
    """
    try:
        chunks, content_type = await run_in_threadpool(app.infra.store.stream, key)
    except ObjectNotFoundError as exc:
        raise NotFoundError(str(exc)) from exc
    name = PurePosixPath(key).name
    return StreamingResponse(
        chunks,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
