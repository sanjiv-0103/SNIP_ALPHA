"""Allow public redirect click inserts to use RETURNING under RLS.

Revision ID: 3ab47c0d8f12
Revises: e8f2b1c7d490
Create Date: 2026-12-14
"""
from typing import Sequence,Union

from alembic import op


revision: str = "3ab47c0d8f12"
down_revision: Union[str,Sequence[str],None] = "e8f2b1c7d490"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.execute("DROP POLICY link_clicks_select_policy ON link_clicks")
    op.execute("""
        CREATE POLICY link_clicks_select_policy ON link_clicks
        FOR SELECT USING (
            COALESCE(current_setting('app.public_redirect', true), 'false') = 'true'
            OR EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_clicks.link_id
                  AND l.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            )
        )
    """)


def downgrade() -> None:
    op.execute("DROP POLICY link_clicks_select_policy ON link_clicks")
    op.execute("""
        CREATE POLICY link_clicks_select_policy ON link_clicks
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_clicks.link_id
                  AND l.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            )
        )
    """)
