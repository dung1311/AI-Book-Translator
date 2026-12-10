"""Command line tool writing the JSON Schemas of the event envelope and payloads."""

import argparse
import json
from pathlib import Path

from abt_contracts.events import json_schemas


def main(argv: list[str] | None = None) -> int:
    """Write one ``<name>.schema.json`` file per schema into a directory.

    Args:
        argv: Command line arguments without the program name.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Export event JSON Schemas")
    parser.add_argument("out_dir", type=Path, help="directory receiving the schema files")
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, schema in json_schemas().items():
        path = args.out_dir / f"{name}.schema.json"
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0
