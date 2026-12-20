"""allow expired link cleanup row locking

Revision ID: 06b8698dcdfd
Revises: 20261220_cleanup_rls
Create Date: 2026-12-20 20:09:02.637521

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '06b8698dcdfd'
down_revision: Union[str, Sequence[str], None] = '20261220_cleanup_rls'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None
def upgrade() -> None:
    op.execute("""
        CREATE POLICY short_links_expired_cleanup_lock_policy
        ON short_links
        FOR UPDATE
        USING (
            COALESCE(
                current_setting('app.expired_link_cleanup',true),
                'false'
            ) = 'true'
            AND deleted_at IS NOT NULL
            AND deleted_at <= NULLIF(
                current_setting('app.expired_link_cleanup_before',true),
                ''
            )::timestamptz
        )
        WITH CHECK (false)
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY short_links_expired_cleanup_lock_policy
        ON short_links
    """)