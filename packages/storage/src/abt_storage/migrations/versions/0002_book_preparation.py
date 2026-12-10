"""book preparation: profiles, address terms, web briefs, glossary origin

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply the migration."""
    op.add_column(
        "books", sa.Column("web_research", sa.Boolean(), nullable=False, server_default="false")
    )
    op.add_column(
        "books", sa.Column("review_glossary", sa.Boolean(), nullable=False, server_default="false")
    )
    op.add_column("books", sa.Column("prepared_at", sa.DateTime(), nullable=True))
    op.alter_column("books", "web_research", server_default=None)
    op.alter_column("books", "review_glossary", server_default=None)
    op.add_column(
        "glossary_terms",
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="term"),
    )
    op.add_column(
        "glossary_terms",
        sa.Column("origin", sa.String(length=16), nullable=False, server_default="manual"),
    )
    op.alter_column("glossary_terms", "kind", server_default=None)
    op.alter_column("glossary_terms", "origin", server_default=None)
    op.create_table(
        "book_profiles",
        sa.Column("book_id", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("style", sa.Text(), nullable=False),
        sa.Column("characters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("research_message", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("book_id"),
    )
    op.create_table(
        "address_terms",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("book_id", sa.String(length=32), nullable=False),
        sa.Column("speaker", sa.Text(), nullable=False),
        sa.Column("listener", sa.Text(), nullable=False),
        sa.Column("self_term", sa.Text(), nullable=False),
        sa.Column("other_term", sa.Text(), nullable=False),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("book_id", "speaker", "listener"),
    )
    op.create_index(op.f("ix_address_terms_book_id"), "address_terms", ["book_id"], unique=False)
    op.create_table(
        "book_briefs",
        sa.Column("identity", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("characters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("identity"),
    )


def downgrade() -> None:
    """Revert the migration."""
    op.drop_table("book_briefs")
    op.drop_index(op.f("ix_address_terms_book_id"), table_name="address_terms")
    op.drop_table("address_terms")
    op.drop_table("book_profiles")
    op.drop_column("glossary_terms", "origin")
    op.drop_column("glossary_terms", "kind")
    op.drop_column("books", "prepared_at")
    op.drop_column("books", "review_glossary")
    op.drop_column("books", "web_research")
