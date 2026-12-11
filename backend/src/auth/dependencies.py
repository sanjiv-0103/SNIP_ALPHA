import jwt
from datetime import datetime,timedelta,timezone
from fastapi import Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import AuthSession,get_db
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)

def session_valid(session,now):
    if not session or session.revoked_at is not None or session.expires_at<=now:
        return False
    if now-session.last_activity_at>=timedelta(minutes=30):
        return False
    user = session.user

    if not user or not user.is_active or not user.tenant.is_active:
        return False

    if not user.authentication:
        return False

    if user.authentication.must_change_password or user.authentication.is_temporary_password:
        return False

    if user.role.role_name=="ADMIN":
        if not user.email_verified_at:
            return False

        if not user.mfa or not user.mfa.is_enabled:
            return False

    return True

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
    session.last_activity_at = now
    db.commit()
    return session