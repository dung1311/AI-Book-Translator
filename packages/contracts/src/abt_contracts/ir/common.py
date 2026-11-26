"""Shared base model, constrained types and source identity schema."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Ratio = Annotated[float, Field(ge=0.0, le=1.0)]
NonNegativeInt = Annotated[int, Field(ge=0)]
PageNumber = Annotated[int, Field(ge=1)]


class StrictModel(BaseModel):
    """Base model that rejects unknown keys and implicit type coercion."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SourceInfo(StrictModel):
    """Identity of a source PDF file.

    Attributes:
        file_name: File name without directory.
        sha256: Hex SHA-256 digest of the file content.
        size_bytes: File size in bytes.
    """

    file_name: str
    sha256: str
    size_bytes: NonNegativeInt
