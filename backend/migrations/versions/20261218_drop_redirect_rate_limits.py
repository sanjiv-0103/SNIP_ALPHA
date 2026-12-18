"""Move redirect rate limiting from PostgreSQL to Redis."""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261218_drop_redirect_rate_limits"
down_revision: Union[str,Sequence[str],None] = "8a6c1f3b92d0"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.drop_table("rate_limits")


def downgrade() -> None:
    op.create_table(
        "rate_limits",
        sa.Column("ip_address",sa.String(length=45),nullable=False),
        sa.Column("window_started_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("request_count",sa.Integer(),nullable=False),
        sa.CheckConstraint(
            "request_count BETWEEN 1 AND 301",
            name="ck_rate_limits_request_count"
        ),
        sa.PrimaryKeyConstraint("ip_address")
    )
