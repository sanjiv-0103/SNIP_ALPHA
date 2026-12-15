import jwt
from datetime import datetime,timedelta,timezone
from fastapi import Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import AuthSession,get_db
from .dev_auth import is_dev_password_only_admin,is_pending_dev_workspace_admin
from .security import decode_access_token
from .tenant_context import set_tenant_context

bearer = HTTPBearer(auto_error=False)

def session_valid(session,now):
    if not session or session.revoked_at is not None or _as_utc(session.expires_at)<=now:
        return False
    if now-_as_utc(session.last_activity_at)>=timedelta(minutes=30):
        return False
    user = session.user
    if not user:
        return False
    bypass_admin_checks=is_dev_password_only_admin(user)
    if (not user.is_active or not user.tenant.is_active) and not (
        bypass_admin_checks and is_pending_dev_workspace_admin(user)
    ):
        return False
    if not user.authentication:
        return False
    if user.authentication.must_change_password or user.authentication.is_temporary_password:
        return False
    if user.role.role_name=="ADMIN" and not bypass_admin_checks:
        if not user.email_verified_at:
            return False
        if not user.mfa or not user.mfa.is_enabled:
            return False
    return True

def _as_utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def get_current_session(credentials:HTTPAuthorizationCredentials=Depends(bearer),db:Session=Depends(get_db)):
    error = HTTPException(
        status_code=401,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate":"Bearer"}
    )
    if not credentials:
        raise error
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
        session_id = int(payload["sid"])
        tenant_id = int(payload["tenant_id"])
    except (jwt.InvalidTokenError,ValueError,TypeError,KeyError):
        raise error
    session = db.get(AuthSession,session_id)
    now = datetime.now(timezone.utc)
    if not session_valid(session,now):
        raise error
    if session.user_id!=user_id or session.user.tenant_id!=tenant_id:
        raise error
    set_tenant_context(db,session.user)
    session.last_activity_at = now
    db.commit()
    return session