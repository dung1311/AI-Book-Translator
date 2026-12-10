"""Library gauges exported by the API process."""

from collections.abc import Iterable

from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Observation
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from abt_storage.models import Book

_NO_STEP = "none"


def register_library_metrics(sessions: sessionmaker[Session]) -> None:
    """Register the ``abt.books`` gauge: books by job status and pipeline step.

    Args:
        sessions: Database session factory queried at each metric collection.
    """

    def observe(_options: CallbackOptions) -> Iterable[Observation]:
        with sessions() as session:
            rows = session.execute(
                select(Book.status, Book.step, func.count()).group_by(Book.status, Book.step)
            ).all()
        return [
            Observation(count, {"status": status, "step": step or _NO_STEP})
            for status, step, count in rows
        ]

    metrics.get_meter("abt.library").create_observable_gauge(
        "abt.books", callbacks=[observe], unit="{book}", description="Books by status and step"
    )
