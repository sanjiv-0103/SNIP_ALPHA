"""Allow shared email domains while keeping user emails unique.

Revision ID: 9c4a0d7b6e21
Revises: 0143bf45669e
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c4a0d7b6e21"
down_revision: Union[str, Sequence[str], None] = "0143bf45669e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicate_email = bind.execute(sa.text(
        "SELECT email FROM users GROUP BY email HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicate_email:
        raise RuntimeError(
            "Cannot enforce globally unique user emails: duplicate emails exist. "
            "Resolve duplicate user accounts before upgrading."
        )

    op.drop_constraint("tenants_email_domain_key", "tenants", type_="unique")
    op.drop_constraint("users_tenant_id_email_key", "users", type_="unique")
    op.create_unique_constraint("uq_users_email", "users", ["email"])


def downgrade() -> None:
    bind = op.get_bind()
    duplicate_domain = bind.execute(sa.text(
        "SELECT email_domain FROM tenants "
        "GROUP BY email_domain HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicate_domain:
        raise RuntimeError(
            "Cannot restore unique tenant email domains while duplicates exist."
        )

    op.drop_constraint("uq_users_email", "users", type_="unique")
    op.create_unique_constraint(
        "users_tenant_id_email_key", "users", ["tenant_id", "email"]
    )
    op.create_unique_constraint(
        "tenants_email_domain_key", "tenants", ["email_domain"]
    )
