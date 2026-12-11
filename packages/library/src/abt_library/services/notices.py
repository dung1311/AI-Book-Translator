"""Notifications shown as toasts by the web UI."""

import json
from typing import Any

import redis

from abt_library.settings import NotifierSettings

NOTICE_FIELD = "notice"


def publish_notice(client: redis.Redis, settings: NotifierSettings, notice: dict[str, Any]) -> None:
    """Append a notification to the Redis stream read by the web UI.

    Args:
        client: Redis client.
        settings: Notifier settings.
        notice: Notification with ``event_id``, ``book_id``, ``level``, ``text`` and
            ``occurred_at``.

    Raises:
        redis.RedisError: If the entry cannot be written.
    """
    client.xadd(
        settings.stream,
        {NOTICE_FIELD: json.dumps(notice, ensure_ascii=False)},
        maxlen=settings.max_len,
        approximate=True,
    )
