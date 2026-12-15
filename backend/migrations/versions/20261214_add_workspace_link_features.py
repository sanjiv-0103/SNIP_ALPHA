"""Add workspace and short link features.

Revision ID: d14a6e9c2f31
Revises: b9408bdd634b
Create Date: 2026-12-14
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str = "d14a6e9c2f31"
down_revision: Union[str,Sequence[str],None] = "b9408bdd634b"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.create_table(
        "short_links",
        sa.Column("link_id",sa.Integer(),primary_key=True),
        sa.Column("tenant_id",sa.Integer(),nullable=False),
        sa.Column("created_by",sa.Integer(),nullable=False),
        sa.Column("slug",sa.String(length=32),nullable=False),
        sa.Column("title",sa.String(length=140),nullable=True),
        sa.Column("destination_url",sa.Text(),nullable=False),
        sa.Column("is_active",sa.Boolean(),server_default=sa.true(),nullable=False),
        sa.Column("deleted_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("length(slug) BETWEEN 3 AND 32",name="ck_short_links_slug_length"),
        sa.ForeignKeyConstraint(
            ["tenant_id","created_by"],
            ["users.tenant_id","users.user_id"],
            name="fk_short_links_tenant_creator"
        ),
        sa.UniqueConstraint("slug",name="uq_short_links_slug")
    )
    op.create_index("ix_short_links_tenant_created","short_links",["tenant_id","created_at"])

    op.create_table(
        "link_clicks",
        sa.Column("click_id",sa.Integer(),primary_key=True),
        sa.Column("link_id",sa.Integer(),nullable=False),
        sa.Column("clicked_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(
            ["link_id"],["short_links.link_id"],
            name="fk_link_clicks_short_link",
            ondelete="CASCADE"
        )
    )
    op.create_index("ix_link_clicks_link_id","link_clicks",["link_id"])
    op.create_index("ix_link_clicks_link_clicked","link_clicks",["link_id","clicked_at"])


def downgrade() -> None:
    op.drop_index("ix_link_clicks_link_clicked",table_name="link_clicks")
    op.drop_index("ix_link_clicks_link_id",table_name="link_clicks")
    op.drop_table("link_clicks")
    op.drop_index("ix_short_links_tenant_created",table_name="short_links")
    op.drop_table("short_links")
