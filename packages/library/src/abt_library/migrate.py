"""``abt-migrate`` command: apply database migrations and create the bucket."""

import argparse
import logging
import sys
from pathlib import Path

from abt_library.errors import AppConfigError
from abt_library.settings import load_app_settings
from abt_storage.blobs import ObjectStore
from abt_storage.migrations import upgrade

_log = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    """Upgrade the database schema to the newest revision and ensure the bucket exists.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(prog="abt-migrate", description=__doc__)
    parser.add_argument("--config", type=Path, default=None, help="app.yaml to use")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        settings = load_app_settings(args.config)
    except AppConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    upgrade(settings.infrastructure.database_url)
    s3 = settings.infrastructure.s3
    ObjectStore(s3.endpoint, s3.access_key, s3.secret_key, s3.bucket, s3.region).ensure_bucket()
    _log.info("Database and bucket are ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
