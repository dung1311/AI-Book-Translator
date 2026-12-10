"""Command-line interface of the translation step."""

import argparse
import logging
import sys
from pathlib import Path

from abt_contracts.ir.translation import Genre, TranslationStatus
from abt_translation.cache import TranslationCache
from abt_translation.errors import TranslationError
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider
from abt_translation.settings import load_translation_settings
from abt_translation.translator import CACHE_FILE_NAME, Translator, load_source_ir

RENDER_IR_FILE_NAME = "render.ir.json"
_LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="abt-translate", description="Translate a source IR into a render IR."
    )
    parser.add_argument("source_ir", type=Path, help="Path to source.ir.json.")
    parser.add_argument(
        "--genre", required=True, choices=[genre.value for genre in Genre], help="Book genre."
    )
    parser.add_argument(
        "-o", "--out", type=Path, required=True, help="Output directory for render.ir.json."
    )
    parser.add_argument("--config", type=Path, default=None, help="Translation settings YAML file.")
    return parser


def _run(args: argparse.Namespace) -> Path:
    """Translate the source IR and write the render IR.

    Args:
        args: Parsed arguments.

    Returns:
        Path of the written render IR.

    Raises:
        TranslationError: If settings, source IR, or the model endpoint fail.
    """
    settings = load_translation_settings(args.config)
    document = load_source_ir(args.source_ir)
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = TranslationCache(out_dir / CACHE_FILE_NAME)
    with OpenAICompatibleProvider(settings.provider) as provider:
        translator = Translator(settings, Genre(args.genre), provider, cache, glossary=[])
        rendered = translator.translate(document)
    target = out_dir / RENDER_IR_FILE_NAME
    target.write_text(rendered.model_dump_json(indent=2), encoding="utf-8")
    counts = {status: 0 for status in TranslationStatus}
    review = 0
    for block in rendered.blocks:
        counts[block.translation.status] += 1
        review += bool(block.translation.review)
    stats = translator.stats
    print(
        f"translated={counts[TranslationStatus.TRANSLATED]} "
        f"failed={counts[TranslationStatus.FAILED]} "
        f"skipped={counts[TranslationStatus.SKIPPED]} review={review} "
        f"requests={stats.requests} cached_items={stats.cached_items} "
        f"tokens_in={stats.tokens_in} tokens_out={stats.tokens_out}"
    )
    return target


def main(argv: list[str] | None = None) -> int:
    """Run the CLI.

    Args:
        argv: Arguments without the program name, or ``None`` for ``sys.argv``.

    Returns:
        Process exit code.
    """
    args = _build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT, stream=sys.stderr)
    try:
        target = _run(args)
    except TranslationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
