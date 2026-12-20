"""Cascade link shares on permanent link deletion."""
from typing import Sequence,Union
from alembic import op

revision: str = "8eb1c6f0a1ee"
down_revision: Union[str,Sequence[str],None] = "06b8698dcdfd"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_link_shares_tenant_link",
        "link_shares",
        type_="foreignkey"
    )
    op.create_foreign_key(
        "fk_link_shares_tenant_link",
        "link_shares",
        "short_links",
        ["tenant_id","link_id"],
        ["tenant_id","link_id"],
        ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_link_shares_tenant_link",
        "link_shares",
        type_="foreignkey"
    )
    op.create_foreign_key(
        "fk_link_shares_tenant_link",
        "link_shares",
        "short_links",
        ["tenant_id","link_id"],
        ["tenant_id","link_id"]
    )