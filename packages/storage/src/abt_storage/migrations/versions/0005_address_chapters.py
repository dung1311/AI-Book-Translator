"""address chapters

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_KEY = "address_terms_book_id_speaker_listener_key"
_NEW_KEY = "address_terms_book_id_speaker_listener_from_chapter_key"


def upgrade() -> None:
    """Apply the migration."""
    op.add_column(
        "address_terms",
        sa.Column("from_chapter", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.drop_constraint(_OLD_KEY, "address_terms", type_="unique")
    op.create_unique_constraint(
        _NEW_KEY, "address_terms", ["book_id", "speaker", "listener", "from_chapter"]
    )


def downgrade() -> None:
    """Revert the migration."""
    op.execute("DELETE FROM address_terms WHERE from_chapter <> 0")
    op.drop_constraint(_NEW_KEY, "address_terms", type_="unique")
    op.create_unique_constraint(_OLD_KEY, "address_terms", ["book_id", "speaker", "listener"])
    op.drop_column("address_terms", "from_chapter")
