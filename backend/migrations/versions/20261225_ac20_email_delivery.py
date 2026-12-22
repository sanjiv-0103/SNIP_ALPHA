"""Add reliable invitation email delivery and tenant-scoped email logs.

Revision ID: 20261225_ac20
Revises: 20261224_ac19
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str="20261225_ac20"
down_revision: Union[str,Sequence[str],None]="20261224_ac19"
branch_labels=None
depends_on=None


def upgrade()->None:
    op.create_unique_constraint(
        "uq_invitations_tenant_id",
        "invitations",
        ["tenant_id","invitation_id"],
    )
    op.create_table(
        "email_logs",
        sa.Column("email_log_id",sa.Integer(),primary_key=True),
        sa.Column("tenant_id",sa.Integer(),nullable=False),
        sa.Column("invitation_id",sa.Integer(),nullable=False),
        sa.Column("actor_user_id",sa.Integer(),nullable=False),
        sa.Column("idempotency_key",sa.String(length=100),nullable=False),
        sa.Column("recipient_email",sa.String(length=254),nullable=False),
        sa.Column("subject",sa.String(length=255),nullable=False),
        sa.Column("payload_ciphertext",sa.Text(),nullable=True),
        sa.Column("status",sa.String(length=20),nullable=False),
        sa.Column("priority",sa.Integer(),server_default="5",nullable=False),
        sa.Column("attempt_count",sa.Integer(),server_default="0",nullable=False),
        sa.Column("total_attempts",sa.Integer(),server_default="0",nullable=False),
        sa.Column("retry_generation",sa.Integer(),server_default="0",nullable=False),
        sa.Column("last_error",sa.String(length=255),nullable=True),
        sa.Column("last_attempt_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("next_attempt_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("sent_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint(
            "status IN ('QUEUED','RETRYING','SENT','FAILED')",
            name="ck_email_logs_status",
        ),
        sa.CheckConstraint("priority BETWEEN 0 AND 10",name="ck_email_logs_priority"),
        sa.CheckConstraint(
            "attempt_count >= 0 AND total_attempts >= 0 AND retry_generation >= 0",
            name="ck_email_logs_attempts",
        ),
        sa.UniqueConstraint(
            "tenant_id","idempotency_key",
            name="uq_email_logs_tenant_idempotency",
        ),
        sa.UniqueConstraint(
            "tenant_id","invitation_id",
            name="uq_email_logs_tenant_invitation",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","invitation_id"],
            ["invitations.tenant_id","invitations.invitation_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","actor_user_id"],
            ["users.tenant_id","users.user_id"],
        ),
    )
    op.create_index(
        "ix_email_logs_tenant_created",
        "email_logs",
        ["tenant_id","created_at"],
    )
    op.create_index(
        "ix_email_logs_tenant_status_created",
        "email_logs",
        ["tenant_id","status","created_at"],
    )
    op.execute("ALTER TABLE email_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE email_logs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY email_logs_select_policy ON email_logs
        FOR SELECT USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                NULLIF(current_setting('app.role', true), '') = 'ADMIN'
                OR actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY email_logs_insert_policy ON email_logs
        FOR INSERT WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
        )
    """)
    op.execute("""
        CREATE POLICY email_logs_update_policy ON email_logs
        FOR UPDATE
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                NULLIF(current_setting('app.role', true), '') = 'ADMIN'
                OR actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                NULLIF(current_setting('app.role', true), '') = 'ADMIN'
                OR actor_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)


def downgrade()->None:
    for policy in (
        "email_logs_update_policy",
        "email_logs_insert_policy",
        "email_logs_select_policy",
    ):
        op.execute(f"DROP POLICY {policy} ON email_logs")
    op.execute("ALTER TABLE email_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE email_logs DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_email_logs_tenant_status_created",table_name="email_logs")
    op.drop_index("ix_email_logs_tenant_created",table_name="email_logs")
    op.drop_table("email_logs")
    op.drop_constraint(
        "uq_invitations_tenant_id",
        "invitations",
        type_="unique",
    )
