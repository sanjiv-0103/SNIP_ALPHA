"""Add idempotent link-share notifications.

Revision ID: 20261224_ac19
Revises: 20261223_q5
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str="20261224_ac19"
down_revision: Union[str,Sequence[str],None]="20261223_q5"
branch_labels=None
depends_on=None


def upgrade()->None:
    op.create_table(
        "share_notifications",
        sa.Column("notification_id",sa.Integer(),primary_key=True),
        sa.Column("tenant_id",sa.Integer(),nullable=False),
        sa.Column("recipient_user_id",sa.Integer(),nullable=False),
        sa.Column("shared_by_user_id",sa.Integer(),nullable=False),
        sa.Column("link_id",sa.Integer(),nullable=False),
        sa.Column("event_id",sa.String(length=36),nullable=False),
        sa.Column("link_title",sa.String(length=140),nullable=True),
        sa.Column("link_slug",sa.String(length=32),nullable=False),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("email_sent_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","recipient_user_id"],
            ["users.tenant_id","users.user_id"],
            name="fk_share_notifications_recipient",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","shared_by_user_id"],
            ["users.tenant_id","users.user_id"],
            name="fk_share_notifications_shared_by",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","link_id"],
            ["short_links.tenant_id","short_links.link_id"],
            name="fk_share_notifications_link",
        ),
        sa.UniqueConstraint(
            "tenant_id","event_id",
            name="uq_share_notifications_tenant_event",
        ),
    )
    op.create_index(
        "ix_share_notifications_recipient_created",
        "share_notifications",
        ["tenant_id","recipient_user_id","created_at"],
    )
    op.execute("ALTER TABLE share_notifications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE share_notifications FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY share_notifications_select_policy ON share_notifications
        FOR SELECT USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                recipient_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                OR shared_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY share_notifications_insert_policy ON share_notifications
        FOR INSERT WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND shared_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
        )
    """)
    op.execute("""
        CREATE POLICY share_notifications_update_policy ON share_notifications
        FOR UPDATE
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND shared_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND shared_by_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
        )
    """)


def downgrade()->None:
    for policy in (
        "share_notifications_update_policy",
        "share_notifications_insert_policy",
        "share_notifications_select_policy",
    ):
        op.execute(f"DROP POLICY {policy} ON share_notifications")
    op.execute("ALTER TABLE share_notifications NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE share_notifications DISABLE ROW LEVEL SECURITY")
    op.drop_index(
        "ix_share_notifications_recipient_created",
        table_name="share_notifications",
    )
    op.drop_table("share_notifications")
