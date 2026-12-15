# openspec: persist-note-tags 2.1
"""unique index on tags.name

Revision ID: c4e91a7b2d08
Revises: 8f86063b4746
Create Date: 2026-12-15 17:50:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e91a7b2d08"
down_revision: str | Sequence[str] | None = "8f86063b4746"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # openspec: persist-note-tags 2.1
    op.create_unique_constraint("tags_name_key", "tags", ["name"])


def downgrade() -> None:
    """Downgrade schema."""
    # openspec: persist-note-tags 2.1
    op.drop_constraint("tags_name_key", "tags", type_="unique")
