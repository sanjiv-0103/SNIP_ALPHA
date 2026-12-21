"""Add asynchronous report records for AC17.

Revision ID: 20261221_ac17
Revises: f5d5f7584a1e
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str="20261221_ac17"
down_revision: Union[str,Sequence[str],None]="f5d5f7584a1e"
branch_labels=None
depends_on=None


def upgrade()->None:
    op.create_table(
        "reports",
        sa.Column("report_id",sa.Integer(),primary_key=True),
        sa.Column("tenant_id",sa.Integer(),nullable=False),
        sa.Column("requested_by",sa.Integer(),nullable=False),
        sa.Column("status",sa.String(length=20),nullable=False,server_default="queued"),
        sa.Column("format",sa.String(length=10),nullable=False,server_default="csv"),
        sa.Column("object_name",sa.Text(),nullable=True),
        sa.Column("error",sa.Text(),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.text("now()"),nullable=False),
        sa.Column("started_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("ready_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint("status IN ('queued','running','ready','failed')",name="ck_reports_status"),
        sa.CheckConstraint("format IN ('csv')",name="ck_reports_format"),
        sa.ForeignKeyConstraint(["tenant_id"],["tenants.tenant_id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id","requested_by"],
            ["users.tenant_id","users.user_id"],
        ),
    )
    op.create_index("ix_reports_tenant_created","reports",["tenant_id","created_at"])
    op.create_index("ix_reports_tenant_id","reports",["tenant_id"])
    op.execute("ALTER TABLE reports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE reports FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY reports_tenant_policy ON reports
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND requested_by = NULLIF(current_setting('app.user_id', true), '')::integer
        )
    """)


def downgrade()->None:
    op.execute("DROP POLICY reports_tenant_policy ON reports")
    op.execute("ALTER TABLE reports DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_reports_tenant_id",table_name="reports")
    op.drop_index("ix_reports_tenant_created",table_name="reports")
    op.drop_table("reports")
