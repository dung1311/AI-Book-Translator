"""Extractor backend implementations and the backend registry."""

from collections.abc import Callable

from abt_contracts.ir.inspection import InspectionSettings
from abt_extraction.backends import docling
from abt_extraction.backends.base import Extractor
from abt_extraction.errors import InspectionConfigError

BACKENDS: dict[str, Callable[[InspectionSettings], Extractor]] = {
    docling.BACKEND_NAME: docling.DoclingExtractor,
}


def create_extractor(settings: InspectionSettings) -> Extractor:
    """Instantiate the backend named by ``settings.extract.backend``.

    Args:
        settings: Settings providing the ``extract`` section.

    Returns:
        The configured extractor.

    Raises:
        InspectionConfigError: If the backend name is not registered.
    """
    factory = BACKENDS.get(settings.extract.backend)
    if factory is None:
        raise InspectionConfigError(
            f"Unknown extract.backend {settings.extract.backend!r}; available: {sorted(BACKENDS)}"
        )
    return factory(settings)
