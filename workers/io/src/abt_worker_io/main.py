"""``abt-worker-io`` command: Temporal worker for the io task queue."""

from abt_library.worker import run
from abt_orchestration import TaskQueue


def main(argv: list[str] | None = None) -> int:
    """Serve the io task queue until stopped.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    return run(TaskQueue.IO, argv)


if __name__ == "__main__":
    raise SystemExit(main())
