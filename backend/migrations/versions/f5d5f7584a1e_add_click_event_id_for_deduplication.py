"""add click event id for deduplication

Revision ID: f5d5f7584a1e
Revises: 8eb1c6f0a1ee
Create Date: 2026-12-21 11:30:14.876151

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f5d5f7584a1e'
down_revision: Union[str, Sequence[str], None] = '8eb1c6f0a1ee'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None
def upgrade()->None:
    op.add_column(
        "link_clicks",
        sa.Column("event_id",sa.String(36),nullable=True)
    )
    op.create_unique_constraint(
        "uq_link_clicks_event_id",
        "link_clicks",
        ["event_id"]
    )

def downgrade()->None:
    op.drop_constraint(
        "uq_link_clicks_event_id",
        "link_clicks",
        type_="unique"
    )
    op.drop_column("link_clicks","event_id")