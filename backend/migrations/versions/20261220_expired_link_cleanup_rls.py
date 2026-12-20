"""Allow the scheduled job to remove links past the trash retention period."""
from typing import Sequence,Union

from alembic import op


revision: str = "20261220_cleanup_rls"
down_revision: Union[str,Sequence[str],None] = "20261218_rate_limit_drop"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY short_links_expired_cleanup_delete_policy ON short_links
        FOR DELETE USING (
            COALESCE(current_setting('app.expired_link_cleanup', true), 'false') = 'true'
            AND deleted_at IS NOT NULL
            AND deleted_at <= NULLIF(
                current_setting('app.expired_link_cleanup_before', true), ''
            )::timestamptz
        )
    """)
    op.execute("""
        CREATE POLICY link_clicks_expired_cleanup_delete_policy ON link_clicks
        FOR DELETE USING (
            COALESCE(current_setting('app.expired_link_cleanup', true), 'false') = 'true'
            AND EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_clicks.link_id
                  AND l.deleted_at IS NOT NULL
                  AND l.deleted_at <= NULLIF(
                      current_setting('app.expired_link_cleanup_before', true), ''
                  )::timestamptz
            )
        )
    """)
    op.execute("""
        CREATE POLICY link_shares_expired_cleanup_delete_policy ON link_shares
        FOR DELETE USING (
            COALESCE(current_setting('app.expired_link_cleanup', true), 'false') = 'true'
            AND EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_shares.link_id
                  AND l.deleted_at IS NOT NULL
                  AND l.deleted_at <= NULLIF(
                      current_setting('app.expired_link_cleanup_before', true), ''
                  )::timestamptz
            )
        )
    """)


def downgrade() -> None:
    op.execute(
        "DROP POLICY link_shares_expired_cleanup_delete_policy ON link_shares"
    )
    op.execute(
        "DROP POLICY link_clicks_expired_cleanup_delete_policy ON link_clicks"
    )
    op.execute(
        "DROP POLICY short_links_expired_cleanup_delete_policy ON short_links"
    )
