"""Add link sharing, RLS, and six-attempt OTP limits.

Revision ID: e8f2b1c7d490
Revises: d14a6e9c2f31
Create Date: 2026-12-14
"""
from typing import Sequence,Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8f2b1c7d490"
down_revision: Union[str,Sequence[str],None] = "d14a6e9c2f31"
branch_labels: Union[str,Sequence[str],None] = None
depends_on: Union[str,Sequence[str],None] = None


def upgrade() -> None:
    op.drop_constraint(
        "email_verifications_failed_attempts_check",
        "email_verifications",
        type_="check"
    )
    op.create_check_constraint(
        "ck_email_verifications_failed_attempts",
        "email_verifications",
        "failed_attempts BETWEEN 0 AND 6"
    )
    op.drop_constraint("login_otps_failed_attempts_check","login_otps",type_="check")
    op.create_check_constraint(
        "ck_login_otps_failed_attempts",
        "login_otps",
        "failed_attempts BETWEEN 0 AND 6"
    )
    op.drop_constraint("password_reset_tokens_failed_attempts_check","password_reset_tokens",type_="check")
    op.create_check_constraint(
        "ck_password_reset_tokens_failed_attempts",
        "password_reset_tokens",
        "failed_attempts BETWEEN 0 AND 6"
    )

    op.create_unique_constraint(
        "uq_short_links_tenant_link","short_links",["tenant_id","link_id"]
    )
    op.create_table(
        "link_shares",
        sa.Column("share_id",sa.Integer(),primary_key=True),
        sa.Column("tenant_id",sa.Integer(),nullable=False),
        sa.Column("link_id",sa.Integer(),nullable=False),
        sa.Column("user_id",sa.Integer(),nullable=False),
        sa.Column("created_by",sa.Integer(),nullable=False),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("expires_at > created_at",name="ck_link_shares_expiry_after_create"),
        sa.ForeignKeyConstraint(
            ["tenant_id","link_id"],
            ["short_links.tenant_id","short_links.link_id"],
            name="fk_link_shares_tenant_link"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","user_id"],
            ["users.tenant_id","users.user_id"],
            name="fk_link_shares_tenant_user"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id","created_by"],
            ["users.tenant_id","users.user_id"],
            name="fk_link_shares_tenant_creator"
        ),
        sa.UniqueConstraint("link_id","user_id",name="uq_link_shares_link_user")
    )
    op.create_index(
        "ix_link_shares_tenant_user_expiry",
        "link_shares",
        ["tenant_id","user_id","expires_at"]
    )

    op.execute("ALTER TABLE short_links ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE short_links FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY short_links_select_policy ON short_links
        FOR SELECT USING (
            (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
                AND (
                    COALESCE(current_setting('app.role', true), '') <> 'VIEWER'
                    OR EXISTS (
                        SELECT 1 FROM link_shares s
                        WHERE s.tenant_id = short_links.tenant_id
                          AND s.link_id = short_links.link_id
                          AND s.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
                          AND s.expires_at > now()
                    )
                )
            )
            OR COALESCE(current_setting('app.public_redirect', true), 'false') = 'true'
        )
    """)
    op.execute("""
        CREATE POLICY short_links_insert_policy ON short_links
        FOR INSERT WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            AND current_setting('app.role', true) IN ('ADMIN','COORDINATOR','MEMBER')
        )
    """)
    op.execute("""
        CREATE POLICY short_links_update_policy ON short_links
        FOR UPDATE
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY short_links_delete_policy ON short_links
        FOR DELETE USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)

    op.execute("ALTER TABLE link_clicks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_clicks FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY link_clicks_select_policy ON link_clicks
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_clicks.link_id
                  AND l.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY link_clicks_insert_policy ON link_clicks
        FOR INSERT WITH CHECK (
            COALESCE(current_setting('app.public_redirect', true), 'false') = 'true'
            OR EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.link_id = link_clicks.link_id
                  AND l.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            )
        )
    """)

    op.execute("ALTER TABLE link_shares ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_shares FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY link_shares_select_policy ON link_shares
        FOR SELECT USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
                OR user_id = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY link_shares_insert_policy ON link_shares
        FOR INSERT WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            AND current_setting('app.role', true) IN ('ADMIN','COORDINATOR','MEMBER')
            AND EXISTS (
                SELECT 1 FROM short_links l
                WHERE l.tenant_id = link_shares.tenant_id
                  AND l.link_id = link_shares.link_id
                  AND (
                      current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                      OR l.created_by = NULLIF(current_setting('app.user_id', true), '')::integer
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY link_shares_update_policy ON link_shares
        FOR UPDATE
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)
    op.execute("""
        CREATE POLICY link_shares_delete_policy ON link_shares
        FOR DELETE USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::integer
            AND (
                current_setting('app.role', true) IN ('ADMIN','COORDINATOR')
                OR created_by = NULLIF(current_setting('app.user_id', true), '')::integer
            )
        )
    """)


def downgrade() -> None:
    for policy,table in (
        ("link_shares_delete_policy","link_shares"),
        ("link_shares_update_policy","link_shares"),
        ("link_shares_insert_policy","link_shares"),
        ("link_shares_select_policy","link_shares"),
        ("link_clicks_insert_policy","link_clicks"),
        ("link_clicks_select_policy","link_clicks"),
        ("short_links_delete_policy","short_links"),
        ("short_links_update_policy","short_links"),
        ("short_links_insert_policy","short_links"),
        ("short_links_select_policy","short_links")
    ):
        op.execute(f"DROP POLICY {policy} ON {table}")
    op.execute("ALTER TABLE link_shares NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_shares DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_clicks NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_clicks DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE short_links NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE short_links DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_link_shares_tenant_user_expiry",table_name="link_shares")
    op.drop_table("link_shares")
    op.drop_constraint("uq_short_links_tenant_link","short_links",type_="unique")
    op.drop_constraint("ck_password_reset_tokens_failed_attempts","password_reset_tokens",type_="check")
    op.create_check_constraint(
        "password_reset_tokens_failed_attempts_check",
        "password_reset_tokens",
        "failed_attempts BETWEEN 0 AND 5"
    )
    op.drop_constraint(
        "ck_email_verifications_failed_attempts",
        "email_verifications",
        type_="check"
    )
    op.create_check_constraint(
        "email_verifications_failed_attempts_check",
        "email_verifications",
        "failed_attempts >= 0"
    )
    op.drop_constraint("ck_login_otps_failed_attempts","login_otps",type_="check")
    op.create_check_constraint(
        "login_otps_failed_attempts_check",
        "login_otps",
        "failed_attempts BETWEEN 0 AND 5"
    )
