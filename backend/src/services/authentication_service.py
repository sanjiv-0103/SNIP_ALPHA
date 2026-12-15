from datetime import datetime,timezone
from fastapi import HTTPException
from sqlalchemy import select
from auth.database import User,UserMFA
from auth.dev_auth import is_dev_password_only_admin,is_pending_dev_workspace_admin
from auth.security import verify_password,DUMMY_HASH
from services.mfa_service import decrypt_secret,verify_totp
from services.session_service import create_session
from services.audit_service import create_audit

def find_user(email,db):
    email = str(email).lower()

    return db.scalar(select(User).where(
        User.email==email
    ))

def validate_account(user,dev_password_only=False):
    if not user:
        raise HTTPException(403,"Account is inactive")

    bypass_admin_checks=dev_password_only and is_dev_password_only_admin(user)

    if user.role.role_name=="ADMIN" and not bypass_admin_checks:
        if not user.email_verified_at:
            raise HTTPException(403,"Email verification required")

        if not user.mfa or not user.mfa.is_enabled:
            raise HTTPException(403,"MFA setup required")

    if (not user.tenant.is_active or not user.is_active) and not (
        bypass_admin_checks and is_pending_dev_workspace_admin(user)
    ):
        raise HTTPException(403,"Account is inactive")

    auth = user.authentication

    if not auth:
        raise HTTPException(403,"Account credentials unavailable")

    if auth.must_change_password or auth.is_temporary_password:
        raise HTTPException(403,"Password change required")

def validate_mfa(user,code,db):
    mfa = db.scalar(select(UserMFA).where(
        UserMFA.user_id==user.user_id
    ))

    if user.role.role_name=="ADMIN":
        if not user.email_verified_at:
            raise HTTPException(403,"Email verification required")

        if not mfa or not mfa.is_enabled:
            raise HTTPException(403,"MFA setup required")

    if mfa and mfa.is_enabled:
        if not code:
            raise HTTPException(401,"MFA code required")

        secret = decrypt_secret(mfa.secret_encrypted)

        if not verify_totp(secret,code):
            raise HTTPException(401,"Invalid MFA code")

def complete_login(user,mfa_code,method,db,ip_address=None,dev_password_only=False):
    bypass_admin_checks=dev_password_only and is_dev_password_only_admin(user)
    validate_account(user,dev_password_only=bypass_admin_checks)
    if bypass_admin_checks:
        now=datetime.now(timezone.utc)
        user.is_active=True
        user.email_verified_at=user.email_verified_at or now
        user.tenant.is_active=True
        user.tenant.verified_at=user.tenant.verified_at or now
    else:
        validate_mfa(user,mfa_code,db)

    tokens = create_session(user,db)

    create_audit(
        db,user.tenant_id,user.user_id,
        "LOGIN_SUCCESS",
        target_user_id=user.user_id,
        reason=method,
        ip_address=ip_address
    )

    db.commit()
    return tokens

def password_login(data,db,ip_address=None):
    user = find_user(data.email,db)
    auth = user.authentication if user else None
    hashed = auth.hashed_pass if auth else DUMMY_HASH

    valid = verify_password(
        data.password.get_secret_value(),hashed
    )

    try:
        if not auth or not valid:
            raise HTTPException(401,"Invalid email or password")

        return complete_login(
            user,
            data.mfa_code,
            "PASSWORD",
            db,
            ip_address,
            dev_password_only=True
        )

    except HTTPException as exc:
        if user:
            create_audit(
                db,user.tenant_id,
                user.user_id if valid and auth else None,
                "LOGIN_FAILED",
                target_user_id=user.user_id,
                reason=str(exc.detail),
                ip_address=ip_address
            )
            db.commit()

        raise