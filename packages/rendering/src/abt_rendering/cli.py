"""Command-line interface of the render step."""

import argparse
import sys
from pathlib import Path

from abt_rendering.errors import RenderError
from abt_rendering.render import load_render_ir, render
from abt_rendering.settings import load_render_settings


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="abt-render", description="Render a render IR into HTML and PDF."
    )
    parser.add_argument("render_ir", type=Path, help="Path to render.ir.json.")
    parser.add_argument("--pdf", type=Path, required=True, help="Source PDF file.")
    parser.add_argument("-o", "--out", type=Path, required=True, help="Output directory.")
    parser.add_argument("--config", type=Path, default=None, help="Render settings YAML file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI.

    Args:
        argv: Arguments without the program name, or ``None`` for ``sys.argv``.

    Returns:
        Process exit code.
    """
    args = _build_parser().parse_args(argv)
    try:
        settings = load_render_settings(args.config)
        document = load_render_ir(args.render_ir)
        outputs = render(document, args.pdf, settings, args.out)
    except RenderError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(outputs.book_html)
    print(outputs.book_pdf)
    print(outputs.review_html)
    return 0


if __name__ == "__main__":
    sys.exit(main())
