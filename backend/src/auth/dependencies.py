import jwt
from datetime import datetime,timezone
from fastapi import Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import AuthSession,get_db
from .security import decode_access_token
#from auth.dependencies import get_current_session

bearer = HTTPBearer(auto_error=False)

def session_valid(session,now):
    if not session or session.revoked_at is not None or session.expires_at<=now:
        return False
    user = session.user
    return bool(user and user.is_active and user.tenant.is_active
        and user.authentication and not user.authentication.must_change_password
        and not user.authentication.is_temporary_password)

def get_current_session(credentials:HTTPAuthorizationCredentials=Depends(bearer),db:Session=Depends(get_db)):
    error = HTTPException(status_code=401,detail="Invalid or expired access token",headers={"WWW-Authenticate":"Bearer"})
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
    return session
