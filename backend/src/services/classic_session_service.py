import secrets
from datetime import datetime,timezone,timedelta
from fastapi import HTTPException
from sqlalchemy import select
from auth.database import AuthSession
from auth.dependencies import session_valid
from auth.security import verify_password,hash_token,DUMMY_HASH
from services.authentication_service import find_user,validate_account,validate_mfa
from services.audit_service import create_audit

SESSION_HOURS=24
COOKIE_NAME="snip_session"

def classic_login(data,db,ip_address=None):
    user=find_user(data.email,db)
    auth=user.authentication if user else None
    hashed=auth.hashed_pass if auth else DUMMY_HASH
    valid=verify_password(data.password.get_secret_value(),hashed)

    if not auth or not valid:
        raise HTTPException(401,"Invalid email or password")

    validate_account(user)
    validate_mfa(user,data.mfa_code,db)

    now=datetime.now(timezone.utc)
    token=secrets.token_urlsafe(32)

    session=AuthSession(
        user_id=user.user_id,
        cookie_token_hash=hash_token(token),
        last_activity_at=now,
        expires_at=now+timedelta(hours=SESSION_HOURS)
    )

    db.add(session)
    user.last_login_at=now

    create_audit(
        db,user.tenant_id,user.user_id,
        "LOGIN_SUCCESS",
        target_user_id=user.user_id,
        reason="CLASSIC_SESSION",
        ip_address=ip_address
    )

    db.commit()
    return token

def get_cookie_session(token,db):
    if not token:
        raise HTTPException(401,"Session cookie required")

    session=db.scalar(select(AuthSession).where(
        AuthSession.cookie_token_hash==hash_token(token)
    ).with_for_update())

    now=datetime.now(timezone.utc)

    if not session_valid(session,now):
        raise HTTPException(401,"Invalid or expired session")

    return session

def classic_logout(session,db):
    session.revoked_at=datetime.now(timezone.utc)

    create_audit(
        db,session.user.tenant_id,session.user_id,
        "LOGOUT",
        target_user_id=session.user_id,
        reason="CLASSIC_SESSION"
    )

    db.commit()