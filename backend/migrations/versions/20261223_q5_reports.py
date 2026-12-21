"""Add report filters, pagination, and retry idempotency.

Revision ID: 20261223_q5
Revises: 20261221_ac17
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str="20261223_q5"
down_revision: Union[str,Sequence[str],None]="20261221_ac17"
branch_labels=None
depends_on=None


def upgrade()->None:
    op.add_column(
        "reports",
        sa.Column("start_date",sa.Date(),nullable=True),
    )
    op.add_column(
        "reports",
        sa.Column("end_date",sa.Date(),nullable=True),
    )
    op.add_column(
        "reports",
        sa.Column("idempotency_key",sa.String(length=64),nullable=True),
    )
    op.execute(
        "UPDATE reports SET start_date=created_at::date, end_date=created_at::date"
    )
    op.alter_column("reports","start_date",nullable=False)
    op.alter_column("reports","end_date",nullable=False)
    op.drop_constraint("ck_reports_format","reports",type_="check")
    op.create_check_constraint(
        "ck_reports_format",
        "reports",
        "format IN ('csv','pdf')",
    )
    op.create_check_constraint(
        "ck_reports_date_range",
        "reports",
        "start_date <= end_date",
    )
    op.create_unique_constraint(
        "uq_reports_tenant_idempotency",
        "reports",
        ["tenant_id","idempotency_key"],
    )
    op.create_index(
        "ix_reports_tenant_page",
        "reports",
        ["tenant_id","report_id"],
    )


def downgrade()->None:
    op.drop_index("ix_reports_tenant_page",table_name="reports")
    op.drop_constraint(
        "uq_reports_tenant_idempotency",
        "reports",
        type_="unique",
    )
    op.drop_constraint(
        "ck_reports_date_range",
        "reports",
        type_="check",
    )
    op.drop_constraint("ck_reports_format","reports",type_="check")
    op.create_check_constraint(
        "ck_reports_format",
        "reports",
        "format IN ('csv')",
    )
    op.drop_column("reports","idempotency_key")
    op.drop_column("reports","end_date")
    op.drop_column("reports","start_date")
