"""Allow prioritized OTP email deliveries through the AC20 worker.

Revision ID: 20261226_ac21
Revises: 20261225_ac20
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str="20261226_ac21"
down_revision: Union[str,Sequence[str],None]="20261225_ac20"
branch_labels=None
depends_on=None


def upgrade()->None:
    op.alter_column(
        "email_logs",
        "invitation_id",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade()->None:
    op.execute("DELETE FROM email_logs WHERE invitation_id IS NULL")
    op.alter_column(
        "email_logs",
        "invitation_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
