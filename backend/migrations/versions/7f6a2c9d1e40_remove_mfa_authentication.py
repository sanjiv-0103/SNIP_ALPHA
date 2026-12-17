"""Remove multi-factor and email-code sign-in storage.

Revision ID: 7f6a2c9d1e40
Revises: 3ab47c0d8f12
Create Date: 2026-12-17
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str = "7f6a2c9d1e40"
down_revision: Union[str,Sequence[str],None] = "3ab47c0d8f12"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.drop_table("user_mfa")
    op.drop_index("ix_login_otps_user_id",table_name="login_otps")
    op.drop_table("login_otps")


def downgrade() -> None:
    op.create_table(
        "user_mfa",
        sa.Column("mfa_id",sa.Integer(),nullable=False),
        sa.Column("user_id",sa.Integer(),nullable=False),
        sa.Column("mfa_type",sa.String(length=50),nullable=False),
        sa.Column("secret_encrypted",sa.Text(),nullable=False),
        sa.Column("is_enabled",sa.Boolean(),nullable=False),
        sa.Column("verified_at",sa.DateTime(timezone=True),nullable=True),
        sa.ForeignKeyConstraint(["user_id"],["users.user_id"]),
        sa.PrimaryKeyConstraint("mfa_id"),
        sa.UniqueConstraint("user_id")
    )
    op.create_table(
        "login_otps",
        sa.Column("otp_id",sa.Integer(),nullable=False),
        sa.Column("user_id",sa.Integer(),nullable=False),
        sa.Column("code_hash",sa.String(length=64),nullable=False),
        sa.Column("failed_attempts",sa.Integer(),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.text("now()"),nullable=False),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("used_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("invalidated_at",sa.DateTime(timezone=True),nullable=True),
        sa.CheckConstraint("failed_attempts BETWEEN 0 AND 6",name="ck_login_otps_failed_attempts"),
        sa.CheckConstraint("expires_at > created_at",name="ck_login_otps_expires_after_created"),
        sa.CheckConstraint("used_at IS NULL OR invalidated_at IS NULL",name="ck_login_otps_used_or_invalidated"),
        sa.ForeignKeyConstraint(["user_id"],["users.user_id"]),
        sa.PrimaryKeyConstraint("otp_id")
    )
    op.create_index("ix_login_otps_user_id","login_otps",["user_id"],unique=False)
