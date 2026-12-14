"""enable rls and revoke api roles

Revision ID: b57742feff90
Revises: 33d49d3f8a53
Create Date: 2026-03-14 17:49:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b57742feff90"
down_revision: str | Sequence[str] | None = "33d49d3f8a53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENABLE_RLS = (
    "ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.notes ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.refresh_tokens ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.tags ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.tags_notes ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.users ENABLE ROW LEVEL SECURITY",
)

_DISABLE_RLS = (
    "ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.notes DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.refresh_tokens DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.tags DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.tags_notes DISABLE ROW LEVEL SECURITY",
    "ALTER TABLE public.users DISABLE ROW LEVEL SECURITY",
)

_REVOKE_ANON = """
DO $body$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
    REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;
  END IF;
END
$body$;
"""

_GRANT_ANON = """
DO $body$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    GRANT ALL ON ALL TABLES IN SCHEMA public TO anon;
    GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon;
  END IF;
END
$body$;
"""


def upgrade() -> None:
    """Lock public tables for PostgREST anon; backend DB role is unchanged."""
    for stmt in _ENABLE_RLS:
        op.execute(stmt)
    op.execute(_REVOKE_ANON)


def downgrade() -> None:
    """Restore anon grants and turn RLS off."""
    op.execute(_GRANT_ANON)
    for stmt in _DISABLE_RLS:
        op.execute(stmt)
