"""Command-line interface for the extraction package (``abt-extract``)."""

import argparse
import sys
import time
from pathlib import Path

from pydantic import ValidationError

from abt_contracts.ir.book import BookDocument
from abt_extraction.errors import ExtractionError
from abt_extraction.evaluation import FixtureScore, GroundTruth, report_markdown, score
from abt_extraction.extract import extract_book
from abt_extraction.inspect import inspect_pdf, load_inspection_settings
from abt_extraction.preview import render_layout_preview

INSPECTION_FILE_NAME = "inspection.json"
SOURCE_IR_FILE_NAME = "source.ir.json"
GROUND_TRUTH_DIR = "ground_truth"
REPORT_JSON_FILE_NAME = "report.json"
REPORT_MARKDOWN_FILE_NAME = "report.md"
_JSON_INDENT = 2


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all subcommands.

    Returns:
        The configured parser.
    """
    parser = argparse.ArgumentParser(prog="abt-extract", description="PDF extraction tools.")
    subcommands = parser.add_subparsers(dest="command", required=True)

    inspect_cmd = subcommands.add_parser("inspect", help="Write an inspection report for a PDF.")
    inspect_cmd.add_argument(
        "--out", type=Path, required=True, help="Output directory for inspection.json."
    )
    inspect_cmd.set_defaults(handler=_run_inspect)

    layout_cmd = subcommands.add_parser(
        "layout", help="Draw layout model regions on every page as PNG images."
    )
    layout_cmd.add_argument(
        "--out", type=Path, required=True, help="Output directory; images go to <out>/layout."
    )
    layout_cmd.set_defaults(handler=_run_layout)

    extract_cmd = subcommands.add_parser(
        "extract", help="Extract blocks in reading order and write source.ir.json."
    )
    extract_cmd.add_argument(
        "--out", type=Path, required=True, help="Output directory for source.ir.json."
    )
    extract_cmd.add_argument(
        "--batch-dir",
        type=Path,
        default=None,
        help="Directory keeping finished page batches; existing batches are reused.",
    )
    extract_cmd.set_defaults(handler=_run_extract)

    evaluate_cmd = subcommands.add_parser(
        "evaluate", help="Extract the fixture PDFs and score them against their ground truth."
    )
    evaluate_cmd.add_argument(
        "fixtures", type=Path, help="Fixtures directory holding ground_truth/ and the PDFs."
    )
    evaluate_cmd.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output directory for <fixture>.ir.json, report.json and report.md.",
    )
    evaluate_cmd.add_argument(
        "--reuse",
        action="store_true",
        help="Score an existing <fixture>.ir.json in the output directory instead of extracting.",
    )
    evaluate_cmd.add_argument(
        "--only", nargs="*", default=[], help="Fixture names to evaluate; all when omitted."
    )
    evaluate_cmd.set_defaults(handler=_run_evaluate)

    for command in (inspect_cmd, layout_cmd, extract_cmd):
        command.add_argument("pdf", type=Path, help="Path to the PDF file.")
    for command in (inspect_cmd, layout_cmd, extract_cmd, evaluate_cmd):
        command.add_argument(
            "--config",
            type=Path,
            default=None,
            help="YAML settings file replacing the bundled one.",
        )
    return parser


def _run_inspect(args: argparse.Namespace) -> Path:
    """Inspect a PDF and write ``inspection.json`` into the output directory.

    Args:
        args: Parsed arguments with ``pdf``, ``out`` and ``config``.

    Returns:
        Path of the written report.

    Raises:
        ExtractionError: If settings or the PDF are invalid.
        OSError: If the report cannot be written.
    """
    settings = load_inspection_settings(args.config)
    report = inspect_pdf(args.pdf, settings)
    args.out.mkdir(parents=True, exist_ok=True)
    out_path = args.out / INSPECTION_FILE_NAME
    out_path.write_text(report.model_dump_json(indent=_JSON_INDENT) + "\n", encoding="utf-8")
    return out_path


def _run_layout(args: argparse.Namespace) -> Path:
    """Write layout preview images for a PDF into ``<out>/layout``.

    Args:
        args: Parsed arguments with ``pdf``, ``out`` and ``config``.

    Returns:
        Directory containing the written images.

    Raises:
        ExtractionError: If settings or the PDF are invalid, or layout analysis fails.
        OSError: If the images cannot be written.
    """
    settings = load_inspection_settings(args.config)
    return render_layout_preview(args.pdf, settings, args.out)


def _run_extract(args: argparse.Namespace) -> Path:
    """Extract a PDF and write ``source.ir.json`` into the output directory.

    Args:
        args: Parsed arguments with ``pdf``, ``out``, ``batch_dir`` and ``config``.

    Returns:
        Path of the written IR file.

    Raises:
        ExtractionError: If settings or the PDF are invalid, or extraction fails.
        OSError: If the file cannot be written.
    """
    settings = load_inspection_settings(args.config)
    if args.batch_dir is not None:
        args.batch_dir.mkdir(parents=True, exist_ok=True)
    document = extract_book(args.pdf, settings, args.batch_dir)
    args.out.mkdir(parents=True, exist_ok=True)
    out_path = args.out / SOURCE_IR_FILE_NAME
    out_path.write_text(document.model_dump_json(indent=_JSON_INDENT) + "\n", encoding="utf-8")
    return out_path


def _run_evaluate(args: argparse.Namespace) -> Path:
    """Extract and score every fixture, then write ``report.json`` and ``report.md``.

    Args:
        args: Parsed arguments with ``fixtures``, ``out``, ``reuse``, ``only`` and
            ``config``.

    Returns:
        Path of the Markdown report.

    Raises:
        ExtractionError: If settings or a PDF are invalid, or extraction fails.
        OSError: If a file cannot be read or written.
        pydantic.ValidationError: If a ground truth or reused IR file is invalid.
    """
    settings = load_inspection_settings(args.config)
    args.out.mkdir(parents=True, exist_ok=True)
    scores: list[FixtureScore] = []
    for path in sorted((args.fixtures / GROUND_TRUTH_DIR).glob("*.json")):
        truth = GroundTruth.model_validate_json(path.read_text(encoding="utf-8"))
        if args.only and truth.fixture not in args.only:
            continue
        ir_path = args.out / f"{truth.fixture}.ir.json"
        seconds: float | None = None
        if args.reuse and ir_path.exists():
            document = BookDocument.model_validate_json(ir_path.read_text(encoding="utf-8"))
        else:
            start = time.monotonic()
            document = extract_book(args.fixtures / truth.pdf, settings)
            seconds = time.monotonic() - start
            ir_path.write_text(
                document.model_dump_json(indent=_JSON_INDENT) + "\n", encoding="utf-8"
            )
        result = score(document, truth).model_copy(update={"seconds": seconds})
        scores.append(result)
        print(result.model_dump_json(), file=sys.stderr)
    (args.out / REPORT_JSON_FILE_NAME).write_text(
        "[" + ",\n".join(item.model_dump_json() for item in scores) + "]\n", encoding="utf-8"
    )
    report_path = args.out / REPORT_MARKDOWN_FILE_NAME
    report_path.write_text(report_markdown(scores), encoding="utf-8")
    return report_path


def main(argv: list[str] | None = None) -> int:
    """Run the ``abt-extract`` command.

    Args:
        argv: Command-line arguments without the program name, or ``None`` for ``sys.argv``.

    Returns:
        Process exit code: 0 on success, 1 on error.
    """
    args = _build_parser().parse_args(argv)
    try:
        out_path = args.handler(args)
    except (ExtractionError, OSError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
