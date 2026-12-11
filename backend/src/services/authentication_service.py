from fastapi import HTTPException
from sqlalchemy import select
from auth.database import Tenant,User,UserMFA
from auth.security import verify_password,DUMMY_HASH
from services.mfa_service import decrypt_secret,verify_totp
from services.session_service import create_session
from services.audit_service import create_audit

def find_user(email,db):
    email = str(email).lower()
    domain = email.rsplit("@",1)[1]

    tenant = db.scalar(select(Tenant).where(
        Tenant.email_domain==domain
    ))

    if not tenant:
        return None

    return db.scalar(select(User).where(
        User.email==email,
        User.tenant_id==tenant.tenant_id
    ))

def validate_account(user):
    if not user or not user.tenant.is_active or not user.is_active:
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

def complete_login(user,mfa_code,method,db,ip_address=None):
    validate_account(user)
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
            user,data.mfa_code,"PASSWORD",db,ip_address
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