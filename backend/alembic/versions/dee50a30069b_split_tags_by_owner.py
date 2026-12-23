# openspec: owner-scoped-note-tags 1.2
"""split tags by owner

Revision ID: dee50a30069b
Revises: c4e91a7b2d08
Create Date: 2026-12-23 15:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "dee50a30069b"
down_revision: str | Sequence[str] | None = "c4e91a7b2d08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # openspec: owner-scoped-note-tags 1.2
    op.drop_constraint("tags_name_key", "tags", type_="unique")
    op.add_column("tags", sa.Column("owner_id", sa.Integer(), nullable=True))
    connection = op.get_bind()
    owned_links = connection.execute(
        sa.text(
            """
            SELECT DISTINCT notes.owner_id, tags.id, tags.name, tags.created_at
            FROM tags_notes
            JOIN notes ON notes.id = tags_notes.note_id
            JOIN tags ON tags.id = tags_notes.tag_id
            """
        )
    ).all()
    for owner_id, old_tag_id, name, created_at in owned_links:
        new_tag_id = connection.execute(
            sa.text(
                """
                INSERT INTO tags (name, created_at, owner_id)
                VALUES (:name, :created_at, :owner_id)
                RETURNING id
                """
            ),
            {"name": name, "created_at": created_at, "owner_id": owner_id},
        ).scalar_one()
        connection.execute(
            sa.text(
                """
                UPDATE tags_notes
                SET tag_id = :new_tag_id
                WHERE tag_id = :old_tag_id
                  AND note_id IN (
                    SELECT notes.id FROM notes WHERE notes.owner_id = :owner_id
                  )
                """
            ),
            {
                "new_tag_id": new_tag_id,
                "old_tag_id": old_tag_id,
                "owner_id": owner_id,
            },
        )
    connection.execute(sa.text("DELETE FROM tags WHERE owner_id IS NULL"))
    op.alter_column("tags", "owner_id", existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key(
        "tags_owner_id_fkey",
        "tags",
        "users",
        ["owner_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "tags_owner_id_name_key",
        "tags",
        ["owner_id", "name"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    # openspec: owner-scoped-note-tags 1.2
    op.drop_constraint("tags_owner_id_name_key", "tags", type_="unique")
    op.drop_constraint("tags_owner_id_fkey", "tags", type_="foreignkey")
    op.drop_column("tags", "owner_id")
