"""restore authenticated grants

Revision ID: 8f86063b4746
Revises: b57742feff90
Create Date: 2026-03-14 17:52:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8f86063b4746"
down_revision: str | Sequence[str] | None = "b57742feff90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Earlier revision briefly revoked authenticated; keep anon revoked only.
_GRANT_AUTHENTICATED = """
DO $body$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    GRANT ALL ON ALL TABLES IN SCHEMA public TO authenticated;
    GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO authenticated;
  END IF;
END
$body$;
"""

_REVOKE_AUTHENTICATED = """
DO $body$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM authenticated;
    REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM authenticated;
  END IF;
END
$body$;
"""


def upgrade() -> None:
    """Re-grant authenticated if the role exists (Supabase); no-op locally."""
    op.execute(_GRANT_AUTHENTICATED)


def downgrade() -> None:
    """Drop authenticated grants again if the role exists."""
    op.execute(_REVOKE_AUTHENTICATED)
