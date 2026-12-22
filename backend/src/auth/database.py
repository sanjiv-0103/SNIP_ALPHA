import os
from pathlib import Path
from dotenv import load_dotenv
from datetime import date,datetime
from sqlalchemy import String,ForeignKey,Integer,Boolean,Date,DateTime,Text,UniqueConstraint,CheckConstraint,ForeignKeyConstraint,Index,create_engine,text
from sqlalchemy.orm import Mapped,mapped_column,DeclarativeBase,relationship,sessionmaker
from sqlalchemy.sql import func

load_dotenv(Path(__file__).resolve().parents[2]/".env")
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False,autoflush=False,bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    user_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    user_name:Mapped[str]=mapped_column(String(100),nullable=False)
    email:Mapped[str] = mapped_column(String(254),nullable=False)
    tenant_id:Mapped[int]=mapped_column(ForeignKey("tenants.tenant_id"),nullable=False,index=True)
    role_id:Mapped[int] = mapped_column(Integer,nullable=False)
    is_active:Mapped[bool] = mapped_column(Boolean,default=True)
    disabled_reason:Mapped[str|None] = mapped_column(Text,nullable=True)
    email_verified_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    last_login_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

    __table_args__ = (
        UniqueConstraint("email",name="uq_users_email"),
        UniqueConstraint("tenant_id","user_id"),
        ForeignKeyConstraint(["tenant_id","role_id"],["roles.tenant_id","roles.role_id"]),
        CheckConstraint("email = lower(email)"),
    )

    tenant = relationship("Tenant",back_populates="users")
    role = relationship("Role",viewonly=True)
    authentication = relationship("Authentication",back_populates="user",uselist=False)
    sessions = relationship("AuthSession",back_populates="user")
    email_verifications = relationship("EmailVerification",back_populates="user")
    oauth_accounts=relationship("OAuthAccount",back_populates="user")


class Tenant(Base):
    __tablename__ = "tenants"

    tenant_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_name:Mapped[str] = mapped_column(String(100),nullable=False)
    email_domain:Mapped[str]=mapped_column(String(255),unique=True,nullable=False)
    is_active:Mapped[bool] = mapped_column(Boolean,default=False)
    verified_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

    __table_args__ = (CheckConstraint("email_domain = lower(email_domain)"),)

    users = relationship("User",back_populates="tenant")
    roles = relationship("Role",back_populates="tenant")
    password_policy = relationship("PasswordPolicy",back_populates="tenant",uselist=False)
    audit_logs = relationship("AuditLog",back_populates="tenant")


class Authentication(Base):
    __tablename__ = "authentication"

    auth_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.user_id"),unique=True,nullable=False)
    hashed_pass:Mapped[str] = mapped_column(String(255),nullable=False)
    is_temporary_password:Mapped[bool] = mapped_column(Boolean,default=False)
    must_change_password:Mapped[bool] = mapped_column(Boolean,default=False)
    password_expires_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    password_changed_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    credential_version:Mapped[int] = mapped_column(Integer,default=1)

    __table_args__ = (
        CheckConstraint("(is_temporary_password=true AND must_change_password=true AND password_expires_at IS NOT NULL) OR (is_temporary_password=false AND must_change_password=false AND password_expires_at IS NULL)"),
        CheckConstraint("credential_version >= 1"),
    )

    user = relationship("User",back_populates="authentication")


class Role(Base):
    __tablename__ = "roles"

    role_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id"),nullable=False,index=True)
    role_name:Mapped[str] = mapped_column(String(50),nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id","role_name"),
        UniqueConstraint("tenant_id","role_id"),
        CheckConstraint("role_name IN ('ADMIN','COORDINATOR','MEMBER','VIEWER')"),
    )

    tenant = relationship("Tenant",back_populates="roles")
    users = relationship("User",viewonly=True)
    role_permissions = relationship("RolePermission",back_populates="role")


class Permission(Base):
    __tablename__ = "permissions"

    permission_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    permission_name:Mapped[str] = mapped_column(String(100),unique=True,nullable=False)

    role_permissions = relationship("RolePermission",back_populates="permission")


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id:Mapped[int] = mapped_column(ForeignKey("roles.role_id"),primary_key=True)
    permission_id:Mapped[int] = mapped_column(ForeignKey("permissions.permission_id"),primary_key=True)

    role = relationship("Role",back_populates="role_permissions")
    permission = relationship("Permission",back_populates="role_permissions")

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    token_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    session_id:Mapped[int] = mapped_column(ForeignKey("auth_sessions.session_id"),nullable=False,index=True)
    token_hash:Mapped[str] = mapped_column(String(255),unique=True,nullable=False)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    revoked_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)

    session = relationship("AuthSession",back_populates="refresh_tokens")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    audit_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id"),nullable=False,index=True)
    actor_user_id:Mapped[int|None] = mapped_column(Integer,nullable=True)
    action:Mapped[str] = mapped_column(String(100),nullable=False)
    target_user_id:Mapped[int|None] = mapped_column(Integer,nullable=True)
    reason:Mapped[str|None] = mapped_column(Text,nullable=True)
    ip_address:Mapped[str|None] = mapped_column(String(45),nullable=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["tenant_id","actor_user_id"],["users.tenant_id","users.user_id"]),
        ForeignKeyConstraint(["tenant_id","target_user_id"],["users.tenant_id","users.user_id"]),
    )

    tenant = relationship("Tenant",back_populates="audit_logs")


class PasswordPolicy(Base):
    __tablename__ = "password_policies"

    policy_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id"),unique=True,nullable=False)
    temporary_password_expiry_hours:Mapped[int] = mapped_column(Integer,default=48)
    force_password_change:Mapped[bool] = mapped_column(Boolean,default=True)

    __table_args__ = (
        CheckConstraint("temporary_password_expiry_hours IN (24,48,168)"),
        CheckConstraint("force_password_change=true"),
    )

    tenant = relationship("Tenant",back_populates="password_policy")


class EmailVerification(Base):
    __tablename__ = "email_verifications"

    verification_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.user_id"),nullable=False,index=True)
    code_hash:Mapped[str] = mapped_column(String(255),nullable=False)
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    verified_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    invalidated_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    failed_attempts:Mapped[int] = mapped_column(Integer,default=0)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

    __table_args__ = (CheckConstraint("failed_attempts BETWEEN 0 AND 6"),)

    user = relationship("User",back_populates="email_verifications")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    session_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.user_id"),nullable=False,index=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    last_activity_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    revoked_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    cookie_token_hash:Mapped[str|None]=mapped_column(String(64),unique=True,nullable=True)
    user = relationship("User",back_populates="sessions")
    refresh_tokens = relationship("RefreshToken",back_populates="session")

class Invitation(Base):
    __tablename__ = "invitations"

    invitation_id:Mapped[int] = mapped_column(primary_key=True)
    tenant_id:Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id"),index=True)
    invited_by:Mapped[int] = mapped_column(Integer)
    full_name:Mapped[str] = mapped_column(String(100))
    email:Mapped[str] = mapped_column(String(254))
    role_id:Mapped[int] = mapped_column(Integer)
    token_hash:Mapped[str] = mapped_column(String(64),unique=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    revoked_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    personal_note:Mapped[str|None]=mapped_column(String(500),nullable=True)
    revoked_reason:Mapped[str|None]=mapped_column(String(500),nullable=True)
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id","invited_by"],["users.tenant_id","users.user_id"]),
        ForeignKeyConstraint(["tenant_id","role_id"],["roles.tenant_id","roles.role_id"]),
        UniqueConstraint("tenant_id","invitation_id",name="uq_invitations_tenant_id"),
        CheckConstraint("email = lower(email)"),
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("accepted_at IS NULL OR revoked_at IS NULL")
    )

class EmailLog(Base):
    __tablename__="email_logs"
    email_log_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int]=mapped_column(Integer,nullable=False)
    invitation_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    actor_user_id:Mapped[int]=mapped_column(Integer,nullable=False)
    idempotency_key:Mapped[str]=mapped_column(String(100),nullable=False)
    recipient_email:Mapped[str]=mapped_column(String(254),nullable=False)
    subject:Mapped[str]=mapped_column(String(255),nullable=False)
    payload_ciphertext:Mapped[str|None]=mapped_column(Text,nullable=True)
    status:Mapped[str]=mapped_column(String(20),nullable=False,default="QUEUED")
    priority:Mapped[int]=mapped_column(Integer,nullable=False,default=5,server_default=text("5"))
    attempt_count:Mapped[int]=mapped_column(Integer,nullable=False,default=0,server_default=text("0"))
    total_attempts:Mapped[int]=mapped_column(Integer,nullable=False,default=0,server_default=text("0"))
    retry_generation:Mapped[int]=mapped_column(Integer,nullable=False,default=0,server_default=text("0"))
    last_error:Mapped[str|None]=mapped_column(String(255),nullable=True)
    last_attempt_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    next_attempt_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    sent_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),nullable=False)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now(),nullable=False)
    __table_args__=(
        UniqueConstraint("tenant_id","idempotency_key",name="uq_email_logs_tenant_idempotency"),
        UniqueConstraint("tenant_id","invitation_id",name="uq_email_logs_tenant_invitation"),
        ForeignKeyConstraint(["tenant_id","invitation_id"],["invitations.tenant_id","invitations.invitation_id"],ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id","actor_user_id"],["users.tenant_id","users.user_id"]),
        CheckConstraint("status IN ('QUEUED','RETRYING','SENT','FAILED')",name="ck_email_logs_status"),
        CheckConstraint("priority BETWEEN 0 AND 10",name="ck_email_logs_priority"),
        CheckConstraint("attempt_count >= 0 AND total_attempts >= 0 AND retry_generation >= 0",name="ck_email_logs_attempts"),
        Index("ix_email_logs_tenant_created","tenant_id","created_at"),
        Index("ix_email_logs_tenant_status_created","tenant_id","status","created_at"),
    )

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    reset_id:Mapped[int] = mapped_column(primary_key=True)
    user_id:Mapped[int] = mapped_column(ForeignKey("users.user_id"),index=True)
    reset_type:Mapped[str] = mapped_column(String(20))
    token_hash:Mapped[str] = mapped_column(String(64))
    failed_attempts:Mapped[int] = mapped_column(Integer,default=0)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    invalidated_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)

    __table_args__ = (
        CheckConstraint("reset_type IN ('OTP','MAGIC_LINK')"),
        CheckConstraint("failed_attempts BETWEEN 0 AND 6"),
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("used_at IS NULL OR invalidated_at IS NULL")
    )

class OAuthAccount(Base):
    __tablename__="oauth_accounts"
    oauth_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.user_id"),nullable=False)
    provider:Mapped[str]=mapped_column(String(50),nullable=False)
    issuer:Mapped[str]=mapped_column(String(255),nullable=False)
    subject:Mapped[str]=mapped_column(String(255),nullable=False)
    email:Mapped[str]=mapped_column(String(254),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
    __table_args__=(
        UniqueConstraint("issuer","subject"),
        UniqueConstraint("user_id","provider")
    )
    user=relationship("User",back_populates="oauth_accounts")

class ShortLink(Base):
    __tablename__ = "short_links"
    link_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int] = mapped_column(Integer,nullable=False)
    created_by:Mapped[int] = mapped_column(Integer,nullable=False)
    slug:Mapped[str] = mapped_column(String(32),unique=True,nullable=False)
    title:Mapped[str|None] = mapped_column(String(140),nullable=True)
    destination_url:Mapped[str] = mapped_column(Text,nullable=False)
    is_active:Mapped[bool] = mapped_column(Boolean,default=True,server_default=text("true"),nullable=False)
    deleted_at:Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id","created_by"],["users.tenant_id","users.user_id"]),
        CheckConstraint("length(slug) BETWEEN 3 AND 32",name="ck_short_links_slug_length"),
        UniqueConstraint("tenant_id","link_id",name="uq_short_links_tenant_link"),
        Index("ix_short_links_tenant_created","tenant_id","created_at"),
    )

class LinkClick(Base):
    __tablename__="link_clicks"
    click_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    link_id:Mapped[int]=mapped_column(ForeignKey("short_links.link_id",ondelete="CASCADE"),nullable=False,index=True)
    clicked_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),nullable=False)
    event_id:Mapped[str|None]=mapped_column(String(36),nullable=True)
    __table_args__=(
        Index("ix_link_clicks_link_clicked","link_id","clicked_at"),
        UniqueConstraint("event_id",name="uq_link_clicks_event_id"),
    )

class LinkShare(Base):
    __tablename__ = "link_shares"
    share_id:Mapped[int] = mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int] = mapped_column(Integer,nullable=False)
    link_id:Mapped[int] = mapped_column(Integer,nullable=False)
    user_id:Mapped[int] = mapped_column(Integer,nullable=False)
    created_by:Mapped[int] = mapped_column(Integer,nullable=False)
    expires_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now(),nullable=False)
    __table_args__ = (
        UniqueConstraint("link_id","user_id",name="uq_link_shares_link_user"),
        ForeignKeyConstraint(["tenant_id","link_id"],["short_links.tenant_id","short_links.link_id"],ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id","user_id"],["users.tenant_id","users.user_id"]),
        ForeignKeyConstraint(["tenant_id","created_by"],["users.tenant_id","users.user_id"]),
        CheckConstraint("expires_at > created_at",name="ck_link_shares_expiry_after_create"),
        Index("ix_link_shares_tenant_user_expiry","tenant_id","user_id","expires_at"),
    )

class ShareNotification(Base):
    __tablename__="share_notifications"
    notification_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int]=mapped_column(Integer,nullable=False)
    recipient_user_id:Mapped[int]=mapped_column(Integer,nullable=False)
    shared_by_user_id:Mapped[int]=mapped_column(Integer,nullable=False)
    link_id:Mapped[int]=mapped_column(Integer,nullable=False)
    event_id:Mapped[str]=mapped_column(String(36),nullable=False)
    link_title:Mapped[str|None]=mapped_column(String(140),nullable=True)
    link_slug:Mapped[str]=mapped_column(String(32),nullable=False)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    email_sent_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),nullable=False)
    __table_args__=(
        UniqueConstraint("tenant_id","event_id",name="uq_share_notifications_tenant_event"),
        ForeignKeyConstraint(
            ["tenant_id","recipient_user_id"],
            ["users.tenant_id","users.user_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id","shared_by_user_id"],
            ["users.tenant_id","users.user_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id","link_id"],
            ["short_links.tenant_id","short_links.link_id"],
        ),
        Index(
            "ix_share_notifications_recipient_created",
            "tenant_id","recipient_user_id","created_at",
        ),
    )
class Report(Base):
    __tablename__="reports"
    report_id:Mapped[int]=mapped_column(Integer,primary_key=True)
    tenant_id:Mapped[int]=mapped_column(ForeignKey("tenants.tenant_id"),nullable=False,index=True)
    requested_by:Mapped[int]=mapped_column(Integer,nullable=False)
    status:Mapped[str]=mapped_column(String(20),default="queued",nullable=False)
    format:Mapped[str]=mapped_column(String(10),default="csv",nullable=False)
    start_date:Mapped[date]=mapped_column(Date,default=date.today,nullable=False)
    end_date:Mapped[date]=mapped_column(Date,default=date.today,nullable=False)
    idempotency_key:Mapped[str|None]=mapped_column(String(64),nullable=True)
    object_name:Mapped[str|None]=mapped_column(Text,nullable=True)
    error:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),nullable=False)
    started_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    ready_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False)
    __table_args__=(
        ForeignKeyConstraint(["tenant_id","requested_by"],["users.tenant_id","users.user_id"]),
        CheckConstraint("status IN ('queued','running','ready','failed')",name="ck_reports_status"),
        CheckConstraint("format IN ('csv','pdf')",name="ck_reports_format"),
        CheckConstraint("start_date <= end_date",name="ck_reports_date_range"),
        UniqueConstraint("tenant_id","idempotency_key",name="uq_reports_tenant_idempotency"),
        Index("ix_reports_tenant_created","tenant_id","created_at"),
        Index("ix_reports_tenant_page","tenant_id","report_id"),
    )